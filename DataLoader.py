from pathlib import Path
import json
from Models import Landmark
import routeOrganizer


class DataLoader:
    def __init__(self, routesObj):
        self.routesObj = routesObj
        self.base_dir = Path.cwd() / "map2seq_v1-0" / "splits"

        self.osm_file = self.base_dir / "osm_landmarks_2017_test.jsonl"
        self.llm_instructions_file = self.base_dir / "llm_instructions_done2.jsonl"
        self.llm_instructions_visibility_file = self.base_dir / "llm_instructions_visibility.jsonl"
        self.google_file = None # defined below in def
        self.images_file = self.base_dir / "routes_view_image"

    def load_all(self):
        self.load_osm_landmarks()
        self.load_instructions_llm()
        self.load_instructions_llm_visibility()
        self.load_google_directions()

    def load_osm_landmarks(self):
        route_lookup = {}
        route_landmark_ids = {}

        for route in self.routesObj.routes:
            route_id = str(route.instructions_id)

            route_lookup[route_id] = route
            route.osm_landmarks = []
            route_landmark_ids[route_id] = set()

        jsonl_records = 0
        matched_routes = 0
        unmatched_routes = 0
        loaded_landmarks = 0
        unique_landmarks = 0
        malformed_lines = 0

        if not self.osm_file.exists():
            raise FileNotFoundError(
                f"OSM-landmark-file not found: {self.osm_file}"
            )

        with self.osm_file.open("r", encoding="utf-8") as file:
            for line_number, line in enumerate(file, start=1):
                line = line.strip()

                if not line:
                    continue

                try:
                    record = json.loads(line)
                    jsonl_records += 1

                except json.JSONDecodeError as error:
                    malformed_lines += 1
                    print(f"invalid JSON-row {line_number}: {error}")
                    continue

                instructions_id = record.get("instructions_id")

                if instructions_id is None:
                    malformed_lines += 1
                    continue

                route_id = str(instructions_id)
                route = route_lookup.get(route_id)

                if route is None:
                    unmatched_routes += 1
                    continue

                matched_routes += 1

                for landmark_data in record.get("landmarks", []):
                    landmark = Landmark()
                    landmark.osm_id = landmark_data.get("osm_id")
                    landmark.osm_type = landmark_data.get("osm_type")
                    landmark.name = landmark_data.get("name")
                    landmark.lat = landmark_data.get("lat")
                    landmark.lng = landmark_data.get("lng")
                    landmark.category = landmark_data.get("category")
                    landmark.tags = landmark_data.get("tags", {})
                    landmark.subcategory = landmark_data.get("subcategory")

                    if landmark.subcategory is None and landmark.category is not None and isinstance(landmark.tags, dict):
                        landmark.subcategory = landmark.tags.get(landmark.category)

                    loaded_landmarks += 1

                    landmark_key = (
                        landmark.osm_type,
                        landmark.osm_id
                    )

                    if landmark_key not in route_landmark_ids[route_id]:
                        route.osm_landmarks.append(landmark)
                        route_landmark_ids[route_id].add(landmark_key)
                        unique_landmarks += 1

        summary = {
            "jsonl_file": self.osm_file,
            "jsonl_records": jsonl_records,
            "matched_routes": matched_routes,
            "unmatched_routes": unmatched_routes,
            "loaded_landmarks": loaded_landmarks,
            "unique_landmarks": unique_landmarks,
            "malformed_lines": malformed_lines
        }

        print("\nOSM landmarks loaded:")
        print(f"JSONL records: {jsonl_records}")
        print(f"Matched routes: {matched_routes}")
        print(f"Loaded landmarks: {loaded_landmarks}")
        print(f"Unique landmarks: {unique_landmarks}")
        print(f"Unmatched routes: {unmatched_routes}")
        print(f"Malformed lines: {malformed_lines}")

        print("\nUnique OSM landmarks per route:")

        for route in self.routesObj.routes:
            print(
                f"Route {route.instructions_id}: "
                f"{len(route.osm_landmarks)} unique landmarks"
            )

        return summary

    def _load_llm_jsonl(self, jsonl_file, target_attribute, label):
        route_lookup = {
            str(route.instructions_id): route
            for route in self.routesObj.routes
        }

        jsonl_records = 0
        matched_routes = 0
        unmatched_routes = 0
        malformed_lines = 0

        if not jsonl_file.exists():
            raise FileNotFoundError(
                f"{label}-file not found: {jsonl_file}"
            )

        with jsonl_file.open("r", encoding="utf-8") as file:
            for line_number, line in enumerate(file, start=1):
                line = line.strip()

                if not line:
                    continue

                try:
                    record = json.loads(line)
                    jsonl_records += 1
                except json.JSONDecodeError as error:
                    malformed_lines += 1
                    print(f"[{label}] invalid JSON-row {line_number}: {error}")
                    continue

                route_id = record.get("route_id")

                if route_id is None:
                    malformed_lines += 1
                    print(f"[{label}] row {line_number} has no route_id.")
                    continue

                route = route_lookup.get(str(route_id))

                if route is None:
                    unmatched_routes += 1
                    print(f"[{label}] no routes found for route_id={route_id}")
                    continue

                llm_instruction = record.get("llm_instruction")

                if not isinstance(llm_instruction, dict):
                    malformed_lines += 1
                    print(
                        f"[{label}] row {line_number} has no valid "
                        f"llm_instruction for route_id={route_id}."
                    )
                    continue

                navigation_instructions = llm_instruction.get("navigation_instructions")

                if navigation_instructions is None:
                    malformed_lines += 1
                    print(f"[{label}] row {line_number} has no navigation_instructions for route_id={route_id}.")
                    continue

                setattr(route, target_attribute, navigation_instructions)
                matched_routes += 1

        summary = {
            "jsonl_file": jsonl_file,
            "jsonl_records": jsonl_records,
            "matched_routes": matched_routes,
            "unmatched_routes": unmatched_routes,
            "malformed_lines": malformed_lines
        }

        print(f"\n{label} loaded:")
        print(f"JSONL records: {jsonl_records}")
        print(f"Matched routes: {matched_routes}")
        print(f"Unmatched routes: {unmatched_routes}")
        print(f"Malformed lines: {malformed_lines}")

        return summary

    def load_instructions_llm(self):
        return self._load_llm_jsonl(
            self.llm_instructions_file,
            "instructions_openAi",
            "LLM instructions"
        )

    def load_instructions_llm_visibility(self):
        return self._load_llm_jsonl(
            self.llm_instructions_visibility_file,
            "instructions_visibility_OpenAi",
            "LLM visibility instructions"
        )


    def load_google_directions(self):
        for route in self.routesObj.routes:
            exist, numSteps = routeOrganizer.getRouteIdExistAndStepNum(route)
            if exist:
                if numSteps == 0:
                    self.google_file = self.base_dir / "0 step" / "google_directions_0_step.jsonl"
                elif numSteps == 1:
                    self.google_file = self.base_dir / "1 step" / "google_directions_1_step.jsonl"
                elif numSteps == 2:
                    self.google_file = self.base_dir / "2 steps" / "google_directions_2_steps.jsonl"
                elif numSteps == 3:
                    self.google_file = self.base_dir / "3 steps" / "google_directions_3_steps.jsonl"
                elif numSteps == 4:
                    self.google_file = self.base_dir / "4 steps" / "google_directions_4_steps.jsonl"
                elif numSteps == 5:
                    self.google_file = self.base_dir / "5 steps" / "google_directions_5_steps.jsonl"

                if not self.google_file.exists():
                    raise FileNotFoundError(f"Google-Directions-file not found: {self.google_file}")

                with self.google_file.open("r", encoding="utf-8") as file:
                    for line in file:
                        if not line.strip():
                            continue

                        record = json.loads(line)
                        if str(record.get("instructions_id")) == str(route.instructions_id): # only take line that is fitting to the route
                            if route is None:
                                continue

                            gr = record.get("google_route", {})
                            route.google_route_distance_m = gr.get("distance_m")
                            route.google_route_duration_s = gr.get("duration_s")
                            route.google_encoded_polyline = gr.get("encoded_polyline")
                            route.google_directions_steps = record.get("google_directions_steps", [])
                            steps = {int(s.step_id): s for s in route.routeSteps}

                            for rs in record.get("route_steps", []):
                                try:
                                    step = steps[int(rs["step_id"])]
                                except:
                                    continue

                                step.google_direction_step_id = rs.get("google_direction_step_id")
                                step.google_instruction = rs.get("google_instruction")
                                step.google_maneuver = rs.get("google_maneuver")
                                step.google_distance_m = rs.get("google_distance_m")
                                step.google_duration_s = rs.get("google_duration_s")
