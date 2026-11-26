import os
import math


class Routes:
    def __init__(self, importDataObj):
        self.test_seen_200 = importDataObj.test_seen_200
        self.nodes = importDataObj.nodes
        self.routes = []

        self.getRoutes()

    def getRoutes(self):
        for tempRoute in self.test_seen_200:
            route = Route()

            route.initial_heading = tempRoute["route"]["initial_heading"]
            route.instructions = tempRoute["instructions"]
            route.instructions_id = tempRoute["instructions_id"]

            pano_path = tempRoute["route"]["pano_path"]
            osm_path = tempRoute["route"]["osm_path"]

            route.createRouteSteps(pano_path=pano_path, osm_path=osm_path, nodes=self.nodes)

            self.routes.append(route)

    def organizeLandmarksAndSteps(self):
        for route in self.routes:
            route.detect_corners(threshold_angle=30)
            route.setLandmarksToClosestSteps()
            route.setLandmarksToCornerSteps(threshold_distance=20)
            route.setOsmLandmarksCornerMatchingToInstructions()
            route.setOsmLandmarksMatchingToInstructions()


class Route:
    def __init__(self):
        self.initial_heading = None

        self.instructions = None
        self.instructions_openAi = None
        self.instructions_visibility_OpenAi = None

        self.instructions_id = None

        self.routeSteps = []

        self.osm_landmarks = []
        self.osm_landmarks_corner_matching_to_human_instructions = []
        self.osm_landmarks_corner_matching_to_openAi_instructions = []
        self.osm_landmarks_corner_matching_to_openAi_visibility_instructions = []
        self.osm_landmarks_matching_to_human_instructions = []
        self.osm_landmarks_matching_to_openAi_instructions = []
        self.osm_landmarks_matching_to_openAi_visibility_instructions = []

        # Google Route
        self.google_directions_steps = []
        self.google_route_distance_m = None
        self.google_route_duration_s = None
        self.google_encoded_polyline = None


    def createRouteSteps(self, pano_path, osm_path, nodes):
        base_folder = os.path.join(
            os.getcwd(),
            "map2seq_v1-0",
            "splits",
            "routes_view_image",
            str(self.instructions_id)
        )

        max_steps = min(len(pano_path), len(osm_path))

        for i in range(max_steps):
            step = RouteStep()

            step.step_id = i + 1
            step.pano_id = pano_path[i]
            step.osm_id = osm_path[i]

            if step.osm_id in nodes:
                step.lat = nodes[step.osm_id][0]
                step.lng = nodes[step.osm_id][1]
            else:
                step.lat = None
                step.lng = None

            image_path = os.path.join(base_folder, f"{step.pano_id}.png")
            step.image_path = image_path if os.path.exists(image_path) else None

            self.routeSteps.append(step)

    def get_start_step(self):
        return self.routeSteps[0] if self.routeSteps else None

    def get_end_step(self):
        return self.routeSteps[-1] if self.routeSteps else None

    def detect_corners(self, threshold_angle=30):
        valid_steps = [s for s in self.routeSteps if s.lat is not None and s.lng is not None]

        if len(valid_steps) < 3:
            # not enough steps
            for step in self.routeSteps:
                step.corner = False
            return

        # start and end are no corners
        valid_steps[0].corner = False
        valid_steps[-1].corner = False

        # calc change in direction
        for i in range(1, len(valid_steps) - 1):
            prev_step = valid_steps[i - 1]
            curr_step = valid_steps[i]
            next_step = valid_steps[i + 1]

            # Bearing of last
            bearing_in = self.calculate_bearing(prev_step.lat, prev_step.lng, curr_step.lat, curr_step.lng)

            # Bearing of current
            bearing_out = self.calculate_bearing(curr_step.lat, curr_step.lng, next_step.lat, next_step.lng)

            curr_step.heading = bearing_in

            diff = abs(bearing_in - bearing_out) % 360
            turn_angle = diff if diff <= 180 else 360 - diff

            curr_step.corner = turn_angle >= threshold_angle

    def calculate_bearing(self, lat1, lon1, lat2, lon2):
        lat1_rad = math.radians(lat1)
        lat2_rad = math.radians(lat2)
        delta_lon_rad = math.radians(lon2 - lon1)

        y = math.sin(delta_lon_rad) * math.cos(lat2_rad)
        x = math.cos(lat1_rad) * math.sin(lat2_rad) - math.sin(lat1_rad) * math.cos(lat2_rad) * math.cos(delta_lon_rad)

        initial_bearing = math.atan2(y, x)
        initial_bearing = math.degrees(initial_bearing)
        compass_bearing = (initial_bearing + 360) % 360

        return compass_bearing

    def setLandmarksToClosestSteps(self):
        for landmark in self.osm_landmarks:
            if landmark.lat is None or landmark.lng is None:
                continue

            closest_distance = float("inf")
            closest_steps = []
            for step in self.routeSteps:
                if step.lat is None or step.lng is None:
                    continue

                distance = step.haversine_distance(
                    step.lat,
                    step.lng,
                    landmark.lat,
                    landmark.lng
                )

                if distance < closest_distance:
                    closest_distance = distance
                    closest_steps = [step]
                elif distance == closest_distance:
                    closest_steps.append(step)

            for step in closest_steps:
                step.osm_landmarks.append({
                    "landmark": landmark,
                    "distance": closest_distance
                })

    def setLandmarksToCornerSteps(self, threshold_distance):
        for step in self.routeSteps:
            if not step.corner or step.lat is None or step.lng is None:
                continue

            step.osm_landmarks_corner = []
            for landmark in self.osm_landmarks:
                if landmark.lat is None or landmark.lng is None:
                    continue

                distance = step.haversine_distance(
                    step.lat,
                    step.lng,
                    landmark.lat,
                    landmark.lng
                )

                if distance <= threshold_distance:
                    step.osm_landmarks_corner.append({
                        "landmark": landmark,
                        "distance": distance
                    })

    def setOsmLandmarksCornerMatchingToInstructions(self):
        for step in self.routeSteps:
            if not step.corner:
                continue

            for item in step.osm_landmarks_corner:
                landmark = item["landmark"]
                distance = item["distance"]
                name = landmark.name

                if not name:
                    continue

                if self.instructions and name.lower() in self.instructions.lower():
                    self.osm_landmarks_corner_matching_to_human_instructions.append({
                        "landmark": landmark,
                        "distance": distance,
                        "stepIdPercent": step.step_id / len(self.routeSteps),
                    })

                if self.instructions_openAi and name.lower() in self.instructions_openAi.lower():
                    self.osm_landmarks_corner_matching_to_openAi_instructions.append({
                        "landmark": landmark,
                        "distance": distance,
                        "stepIdPercent": step.step_id / len(self.routeSteps),
                    })

                if self.instructions_visibility_OpenAi and name.lower() in self.instructions_visibility_OpenAi.lower():
                    self.osm_landmarks_corner_matching_to_openAi_visibility_instructions.append({
                        "landmark": landmark,
                        "distance": distance,
                        "stepIdPercent": step.step_id / len(self.routeSteps),
                    })

    def setOsmLandmarksMatchingToInstructions(self):
        for step in self.routeSteps:
            for item in step.osm_landmarks:
                landmark = item["landmark"]
                distance = item["distance"]
                name = landmark.name

                if not name:
                    continue

                if self.instructions and name.lower() in self.instructions.lower():
                    self.osm_landmarks_matching_to_human_instructions.append({
                        "landmark": landmark,
                        "distance": distance,
                        "stepIdPercent": step.step_id / len(self.routeSteps),
                    })

                if self.instructions_openAi and name.lower() in self.instructions_openAi.lower():
                    self.osm_landmarks_matching_to_openAi_instructions.append({
                        "landmark": landmark,
                        "distance": distance,
                        "stepIdPercent": step.step_id / len(self.routeSteps),
                    })

                if self.instructions_visibility_OpenAi and name.lower() in self.instructions_visibility_OpenAi.lower():
                    self.osm_landmarks_matching_to_openAi_visibility_instructions.append({
                        "landmark": landmark,
                        "distance": distance,
                        "stepIdPercent": step.step_id / len(self.routeSteps),
                    })


class RouteStep:
    def __init__(self):
        self.step_id = None

        self.corner = None

        self.lat = None
        self.lng = None

        self.osm_id = None
        self.pano_id = None

        self.heading = None

        self.image_path = None
        self.metadata = None

        self.osm_landmarks = [] # landmarks that are closest this step of all landmarks of the route
        self.osm_landmarks_corner = [] # landmarks that are within threshold_distance of all landmarks of the route

        # Google RouteStep
        self.google_direction_step_id = None
        self.google_instruction = None
        self.google_maneuver = None
        self.google_distance_m = None
        self.google_duration_s = None

    def haversine_distance(self, lat1, lon1, lat2, lon2):
        R = 6371000.0

        phi1 = math.radians(lat1)
        phi2 = math.radians(lat2)
        delta_phi = math.radians(lat2 - lat1)
        delta_lambda = math.radians(lon2 - lon1)

        a = (math.sin(delta_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2)
        c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))

        return R * c
