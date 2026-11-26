from collections import OrderedDict
from typing import Any, Optional
import OpenAi
import json
import os


OUTPUT_FILE = os.path.join(os.getcwd(), "map2seq_v1-0", "splits", "llm_instructions.jsonl")


def SaveLLMInstruction(route):
    if route.instructions_openAi is None:
        return

    record = {
        "route_id": route.instructions_id,
        "llm_instruction": route.instructions_openAi
    }

    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

    with open(OUTPUT_FILE, "a", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False)
        f.write("\n")


def parse_llm_json_response(response: str) -> dict:
    if not response or not response.strip():
        raise ValueError("The LLM returned an empty response.")

    cleaned_response = response.strip()

    if cleaned_response.startswith("```"):
        lines = cleaned_response.splitlines()

        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]

        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]

        cleaned_response = "\n".join(lines).strip()

    return json.loads(cleaned_response)


def _get_value(obj: Any, *names: str, default=None):
    for name in names:
        if isinstance(obj, dict) and name in obj:
            return obj.get(name)
        if hasattr(obj, name):
            return getattr(obj, name)
    return default


def _landmark_key(landmark: Any) -> tuple:
    osm_type = _get_value(landmark, "osm_type")
    osm_id = _get_value(landmark, "osm_id")

    if osm_type is not None or osm_id is not None:
        return osm_type, osm_id

    return (
        _get_value(landmark, "name"),
        _get_value(landmark, "category"),
        _get_value(landmark, "subcategory"),
        _get_value(landmark, "lat", "latitude"),
        _get_value(landmark, "lng", "longitude"),
    )


def _landmark_to_compact_dict(landmark: Any) -> dict:
    return {
        "name": _get_value(landmark, "name"),
        "category": _get_value(landmark, "category"),
        "subcategory": _get_value(landmark, "subcategory"),
        "latitude": _get_value(landmark, "lat", "latitude"),
        "longitude": _get_value(landmark, "lng", "longitude"),
    }


def _google_step_to_compact_dict(google_step: Any) -> dict:
    return {
        "google_step_id": _get_value(
            google_step,
            "google_step_id",
            "step_id",
        ),
        "instruction": _get_value(google_step, "instruction"),
        "maneuver": _get_value(google_step, "maneuver"),
        "distance_m": _get_value(google_step, "distance_m"),
        "duration_s": _get_value(google_step, "duration_s"),
        "start": {
            "latitude": _get_value(google_step, "start_lat"),
            "longitude": _get_value(google_step, "start_lng"),
        },
        "end": {
            "latitude": _get_value(google_step, "end_lat"),
            "longitude": _get_value(google_step, "end_lng"),
        },
    }


def _has_valid_image(step: Any) -> bool:
    image_path = getattr(step, "image_path", None)
    return bool(image_path)


def _build_image_data(route) -> tuple[list[str], list[dict], dict[int, int]]:
    image_paths: list[str] = []
    image_mapping: list[dict] = []
    image_number_by_step: dict[int, int] = {}

    for step in route.routeSteps:
        if not _has_valid_image(step):
            continue

        image_paths.append(step.image_path)
        image_number = len(image_paths)
        image_number_by_step[step.step_id] = image_number

        image_mapping.append({
            "image_number": image_number,
            "route_step_id": step.step_id,
        })

    return image_paths, image_mapping, image_number_by_step


def _build_route_landmarks(route) -> list[dict]:
    unique_landmarks: OrderedDict[tuple, dict] = OrderedDict()

    for step in route.routeSteps:
        for landmark in getattr(step, "osm_landmarks", []) or []:
            key = _landmark_key(landmark)

            if key not in unique_landmarks:
                record = _landmark_to_compact_dict(landmark)
                record["near_route_step_ids"] = []
                unique_landmarks[key] = record

            if step.step_id not in unique_landmarks[key]["near_route_step_ids"]:
                unique_landmarks[key]["near_route_step_ids"].append(step.step_id)

    return list(unique_landmarks.values())


def _build_relevant_route_context(
    route,
    image_number_by_step: dict[int, int],
) -> list[dict]:
    context: list[dict] = []
    previous_google_step_id: Optional[int] = None
    last_index = len(route.routeSteps) - 1

    for index, step in enumerate(route.routeSteps):
        google_step_id = getattr(step, "google_direction_step_id", None)
        has_landmarks = bool(getattr(step, "osm_landmarks", []) or [])
        has_image = step.step_id in image_number_by_step
        is_start = index == 0
        is_destination = index == last_index
        is_maneuver_change = (
            google_step_id is not None
            and google_step_id != previous_google_step_id
        )

        if not (
            is_start
            or is_destination
            or is_maneuver_change
            or has_image
            or has_landmarks
        ):
            previous_google_step_id = google_step_id
            continue

        context.append({
            "route_step_id": step.step_id,
            "latitude": step.lat,
            "longitude": step.lng,
            "google_step_id": google_step_id,
            "street_view_image_number": image_number_by_step.get(step.step_id),
            "nearby_landmark_names": [
                _get_value(landmark, "name")
                for landmark in (getattr(step, "osm_landmarks", []) or [])
                if _get_value(landmark, "name")
            ],
            "role": {
                "start": is_start,
                "destination": is_destination,
                "maneuver_change": is_maneuver_change,
            },
        })

        previous_google_step_id = google_step_id

    return context


def build_prompt_for_route(route) -> tuple[str, list[str]]:
    if not route.routeSteps:
        raise ValueError(f"Route {route.instructions_id} contains no route steps.")

    start_step = route.get_start_step()
    end_step = route.get_end_step()

    image_paths, image_mapping, image_number_by_step = _build_image_data(route)

    route_data = {
        "route": {
            "route_id": route.instructions_id,
            "start": {
                "route_step_id": start_step.step_id,
                "latitude": start_step.lat,
                "longitude": start_step.lng,
            },
            "destination": {
                "route_step_id": end_step.step_id,
                "latitude": end_step.lat,
                "longitude": end_step.lng,
            },
            "initial_heading_degrees": route.initial_heading,
            "distance_m": route.google_route_distance_m,
            "duration_s": route.google_route_duration_s,
        },
        "google_navigation_steps": [
            _google_step_to_compact_dict(step)
            for step in (route.google_directions_steps or [])
        ],
        "route_landmark_candidates": _build_route_landmarks(route),
        "relevant_route_context": _build_relevant_route_context(
            route,
            image_number_by_step,
        ),
        "street_view": {
            "available_for_route": bool(image_paths),
            "available_image_count": len(image_paths),
            "image_mapping": image_mapping,
        },
    }

    input_text = f"""
You are a human-centred pedestrian navigation and spatial narration assistant.
Generate one natural, concise, and human-like pedestrian route description. The experiment evaluates the naturalness of the generated instructions and the landmarks selected by the model.
INPUT SOURCES
1.  GOOGLE STREET VIEW IMAGES
•   Attached images correspond to street_view.image_mapping in ascending image-number order.
•   Use visible evidence to assess whether a potential landmark is recognisable, distinctive, stable, visible, and useful for navigation.
•   An image may contain no useful landmark.
•   Images are available only for the listed route steps.
•   Look for permanent visual infrastructure such as traffic lights, pedestrian crossings, or signalized intersections in the images, as these are highly effective for pedestrian navigation even if not listed in OSM.
•   Consider the current viewpoint when assessing whether a landmark is visible and useful for navigation.
2.  OSM LANDMARK CANDIDATES
•   route_landmark_candidates and near_route_step_ids provide supplementary reference data for nearby named OSM objects.
•   Primary landmark selection must be based on visual evidence from the images; do not rely solely on the OSM list.
•   Use OSM candidates only as optional support to identify or confirm features that are clearly visible, prominent, and useful in the imagery.
•   Ignore candidates that are visually insignificant, missing from the images, temporary, distant, ambiguous, or irrelevant.
3.  GOOGLE ROUTES INFORMATION
•   Use google_navigation_steps as the supportive reference.
•   Use maneuvers, street names, geometry, and distances to preserve route correctness.
•   Avoid copying Google's phrasing directly; instead, write smooth, natural walking instructions.
4.  RELEVANT ROUTE CONTEXT
•   relevant_route_context contains only start, destination, maneuver-change, image, or landmark-relevant route steps.
•   street_view_image_number links a context step to an attached image.
•   nearby_landmark_names highlights which OSM landmark candidates are located near each step.
LANDMARK-SELECTION PRINCIPLES
Prefer landmarks that are visually distinctive, stable, visible from the current viewpoint, close to a decision point, and useful for orientation, turning, confirmation, or recognising the destination.
Actively include functional visual cues from Street View—such as traffic lights, pedestrian signals, or crossings—for turn, decision, or confirmation points (e.g., "turn left at the traffic light"). For unnamed features like traffic lights, use a clear descriptive name (e.g., "traffic light", "pedestrian crossing") in selected_landmarks.
VISIBILITY AND TEMPORAL CONTEXT
•   Assess the visual visibility of each selected landmark based on the available Street View imagery for the relevant route step.
•   Consider viewpoint, distance, occlusion, lighting, contrast, and image quality when assessing visibility.
•   Distinguish between a landmark being physically present and being visually recognisable to a pedestrian from the current viewpoint.
•   Do not assume that a landmark is visible merely because it appears in OSM or is geographically close to the route.
•   If a landmark is only partially visible but its identity is still reasonably recognisable, classify it as partially_visible.
•   If visibility cannot be determined reliably from the available imagery, classify it as uncertain.
•   If temporal context is explicitly provided in the input, consider how the stated conditions may affect landmark visibility and recognisability.
•   Do not invent temporal or visual evidence that is not supported by the provided input.
•   If a landmark remains useful despite limited visibility, it may still be selected, but the reduced visibility should be reflected in visibility and, where appropriate, in selection_reason.
GROUNDING RULES
•   Do not invent landmarks, street names, turns, distances, or environmental details.
•   A landmark may be selected when supported by OSM, Street View, or both.
•   Use source = street_view_and_osm only when the named OSM candidate is also visibly supported by an attached image.
•   Use source = osm_only when the landmark comes from OSM but is not visually confirmed.
•   Use source = street_view_only only for a clearly visible and useful unnamed visual feature that is not represented by an OSM candidate.
•   If visual information is absent at a step, never describe an OSM candidate as visually confirmed.
•   Never use temporary objects (like trucks, buses, parked cars, or construction barriers) as navigation landmarks.
•   If a permanent OSM landmark is partially obscured by a temporary object in Street View, still select it if its visible parts (building geometry, roof, context) confirm its presence.
•   Do not mention the temporary obstruction (e.g., "the truck") in navigation_instructions.
•   If no Street View images exist for the route, state this in street_view_note.
•   If images cover only part of the route, state this limitation briefly in street_view_note.
•   Do not mention route-step IDs, Google-step IDs, image numbers, coordinates, or other technical identifiers in navigation_instructions.
•   Do not create one sentence for every route data point. Combine consecutive movement into meaningful actions.
•   Clearly describe departure and arrival.
OUTPUT FORMAT
Return valid JSON only, without Markdown or commentary, using exactly this structure:
{{
  "route_id": "...",
  "street_view_note": "...",
  "selected_landmarks": [
    {{
      "name": "...",
      "associated_route_step_ids": [1],
      "source": "street_view_and_osm | street_view_only | osm_only",
      "navigation_function": "orientation | turn | confirmation | destination",
      "visibility": "clearly_visible | partially_visible | poorly_visible | not_visible | uncertain",
      "selection_reason": "Brief evidence-based reason for selecting this landmark."
    }}
  ],
  "navigation_instructions": "A coherent pedestrian route description in natural English."
}}
LANDMARK INTEGRATION REQUIREMENT
•   MANDATORY INCLUSION: Every landmark listed in selected_landmarks MUST be explicitly mentioned by name in navigation_instructions.
•   Do not list any landmark under selected_landmarks if it is not used directly in the navigation_instructions text.
•   The visibility classification must reflect the visual evidence available for the corresponding route step.

ROUTE DATA
{json.dumps(route_data, ensure_ascii=False, separators=(",", ":"))}
""".strip()

    return input_text, image_paths


def setInstructions_openAi(routesObj, max_routes=50, overwrite=True):
    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

    if overwrite:
        with open(OUTPUT_FILE, "w", encoding="utf-8"):
            pass

    processed_routes = []

    for route in routesObj.routes[:max_routes]:
        print(f"Processing route {route.instructions_id}...")

        input_text, image_paths = build_prompt_for_route(route)

        response = OpenAi.getOpenAIFeedbackWithImage(
            input_text=input_text,
            image_paths=image_paths,
        )

        try:
            route.instructions_openAi = parse_llm_json_response(response)
        except (ValueError, json.JSONDecodeError) as error:
            print(
                f"Could not parse LLM response for route "
                f"{route.instructions_id}: {error}"
            )
            print("Raw response:")
            print(repr(response))
            continue

        SaveLLMInstruction(route)
        processed_routes.append(route)

    return processed_routes