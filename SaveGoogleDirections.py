from pathlib import Path
import json
import math
import time
import requests
import ApiCodes


API_KEY = ApiCodes.API_KEY_GOOGLE
ROUTES_API_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
OUTPUT_FILE = Path.cwd() / "map2seq_v1-0" / "splits" / "google_directions.jsonl"


def save_google_directions(
    routes_obj,
    max_routes=50,
    language_code="en",
    sleep_seconds=0.2,
    output_file=OUTPUT_FILE,
):

    routes = routes_obj.routes[:max_routes]
    output_file = Path(output_file)

    print("Collecting Google directions...")

    successful_routes = 0
    failed_routes = 0
    failed_route_details = []

    for route_index, route in enumerate(routes, start=1):
        try:
            print(
                f"Route {route_index}/{len(routes)}: "
                f"{route.instructions_id}"
            )

            response_data = request_google_directions(
                route=route,
                language_code=language_code,
            )

            google_steps, route_information = extract_google_steps(
                response_data
            )

            if not route_information:
                raise ValueError(
                    f"No google route information found for: {route.instructions_id}."
                )

            record = create_jsonl_record(
                route=route,
                google_steps=google_steps,
                route_information=route_information,
            )

            append_record_to_jsonl(
                record=record,
                output_file=output_file,
            )

            successful_routes += 1

            print(f"{len(google_steps)} Google navigation steps saved.")
            time.sleep(sleep_seconds)

        except Exception as error:
            failed_routes += 1
            failed_route_details.append({
                "instructions_id": route.instructions_id,
                "error": str(error),
            })

            print(f"Route {route.instructions_id} failed: {error}")

    summary = {
        "output_file": str(output_file),
        "requested_routes": len(routes),
        "successful_routes": successful_routes,
        "failed_routes": failed_routes,
        "failed_route_details": failed_route_details,
    }

    print("\nGoogle directions finished.")
    print(summary)

    return summary


def create_jsonl_record(route, google_steps, route_information):
    route_step_records = create_route_step_records(
        route=route,
        google_steps=google_steps,
    )

    return {
        "instructions_id": route.instructions_id,
        "google_route": {
            "distance_m": route_information.get("distance_m"),
            "duration_s": route_information.get("duration_s"),
            "encoded_polyline": route_information.get("encoded_polyline"),
        },
        "google_directions_steps": google_steps,
        "route_steps": route_step_records,
    }


def create_route_step_records(route, google_steps):
    records = []

    for route_step in route.routeSteps:
        nearest_google_step = find_nearest_google_step(
            route_step=route_step,
            google_steps=google_steps,
        )

        record = {
            "step_id": route_step.step_id,
            "pano_id": route_step.pano_id,
            "osm_id": route_step.osm_id,
            "lat": route_step.lat,
            "lng": route_step.lng,
            "google_direction_step_id": None,
            "google_instruction": None,
            "google_maneuver": None,
            "google_distance_m": None,
            "google_duration_s": None,
        }

        if nearest_google_step is not None:
            record.update({
                "google_direction_step_id": nearest_google_step.get("google_step_id"),
                "google_instruction": nearest_google_step.get("instruction"),
                "google_maneuver": nearest_google_step.get("maneuver"),
                "google_distance_m": nearest_google_step.get("distance_m"),
                "google_duration_s": nearest_google_step.get("duration_s"),
            })

        records.append(record)

    return records


def find_nearest_google_step(route_step, google_steps):
    if route_step.lat is None or route_step.lng is None:
        return None

    nearest_google_step = None
    nearest_distance = float("inf")

    for google_step in google_steps:
        start_lat = google_step.get("start_lat")
        start_lng = google_step.get("start_lng")

        if start_lat is None or start_lng is None:
            continue

        distance = haversine_distance_m(
            route_step.lat,
            route_step.lng,
            start_lat,
            start_lng,
        )

        if distance < nearest_distance:
            nearest_distance = distance
            nearest_google_step = google_step

    return nearest_google_step


def append_record_to_jsonl(record, output_file=OUTPUT_FILE):
    output_file = Path(output_file)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    with output_file.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")


def haversine_distance_m(lat1, lng1, lat2, lng2):
    earth_radius_m = 6371000

    lat1 = math.radians(float(lat1))
    lat2 = math.radians(float(lat2))

    delta_lat = lat2 - lat1
    delta_lng = math.radians(float(lng2) - float(lng1))

    value = math.sin(delta_lat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lng / 2) ** 2

    return 2 * earth_radius_m * math.atan2(math.sqrt(value), math.sqrt(1 - value))


def duration_to_seconds(duration):
    if not duration:
        return None

    return float(duration.removesuffix("s"))


def extract_google_steps(response_data):
    routes = response_data.get("routes", [])

    if not routes:
        return [], {}

    google_route = routes[0]
    extracted_steps = []
    google_step_id = 1

    for leg_index, leg in enumerate(
        google_route.get("legs", []),
        start=1,
    ):
        for step in leg.get("steps", []):
            navigation = step.get("navigationInstruction", {})

            start_lat_lng = (step.get("startLocation", {}).get("latLng", {}))
            end_lat_lng = (step.get("endLocation", {}).get("latLng", {}))

            extracted_steps.append({
                "google_step_id": google_step_id,
                "leg_id": leg_index,
                "instruction": navigation.get("instructions"),
                "maneuver": navigation.get("maneuver"),
                "distance_m": step.get("distanceMeters"),
                "duration_s": duration_to_seconds(step.get("staticDuration")),
                "start_lat": start_lat_lng.get("latitude"),
                "start_lng": start_lat_lng.get("longitude"),
                "end_lat": end_lat_lng.get("latitude"),
                "end_lng": end_lat_lng.get("longitude"),
                "encoded_polyline": (step.get("polyline", {}).get("encodedPolyline")),
            })

            google_step_id += 1

    route_information = {
        "distance_m": google_route.get("distanceMeters"),
        "duration_s": duration_to_seconds(google_route.get("duration")),
        "encoded_polyline": (google_route.get("polyline", {}).get("encodedPolyline")),
    }

    return extracted_steps, route_information


def build_waypoints(route, max_intermediates=3):
    valid_steps = [step for step in route.routeSteps if step.lat is not None and step.lng is not None]

    if len(valid_steps) < 2:
        return None, None, []

    origin = valid_steps[0]
    destination = valid_steps[-1]

    possible_intermediates = valid_steps[1:-1]

    if max_intermediates <= 0:
        selected_intermediates = []

    elif len(possible_intermediates) == 0:
        selected_intermediates = []

    elif max_intermediates == 1:
        middle_index = len(possible_intermediates) // 2
        selected_intermediates = [possible_intermediates[middle_index]]

    elif len(possible_intermediates) <= max_intermediates:
        selected_intermediates = possible_intermediates

    else:
        selected_indices = [
            round(i * (len(possible_intermediates) - 1) / (max_intermediates - 1))
            for i in range(max_intermediates)
        ]

        selected_intermediates = [possible_intermediates[index] for index in selected_indices]

    intermediates = []

    for step in selected_intermediates:
        intermediates.append({
            "location": {
                "latLng": {
                    "latitude": float(step.lat),
                    "longitude": float(step.lng)
                }
            },
            "via": True
        })

    return origin, destination, intermediates


def request_google_directions(route, language_code="en"):
    origin, destination, intermediates = build_waypoints(route, max_intermediates=0) # set here the number of intermediate steps

    if origin is None or destination is None:
        raise ValueError(f"Route {route.instructions_id} contains less then 2 valid coordinates.")

    request_body = {
        "origin": {
            "location": {
                "latLng": {
                    "latitude": float(origin.lat),
                    "longitude": float(origin.lng),
                }
            }
        },
        "destination": {
            "location": {
                "latLng": {
                    "latitude": float(destination.lat),
                    "longitude": float(destination.lng),
                }
            }
        },
        "travelMode": "WALK",
        "languageCode": language_code,
        "units": "METRIC",
        "computeAlternativeRoutes": False,
    }

    if intermediates:
        request_body["intermediates"] = intermediates

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": API_KEY,
        "X-Goog-FieldMask": (
            "routes.distanceMeters,"
            "routes.duration,"
            "routes.polyline.encodedPolyline,"
            "routes.legs.steps.distanceMeters,"
            "routes.legs.steps.staticDuration,"
            "routes.legs.steps.startLocation,"
            "routes.legs.steps.endLocation,"
            "routes.legs.steps.navigationInstruction,"
            "routes.legs.steps.polyline.encodedPolyline"
        ),
    }

    response = requests.post(
        ROUTES_API_URL,
        headers=headers,
        json=request_body,
        timeout=60,
    )

    if response.status_code != 200:
        print(response.text[:2000])

    response.raise_for_status()
    return response.json()
