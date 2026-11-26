import os
import folium
import json


DEFAULT_GOOGLE_DIRECTIONS_FILE = os.path.join(os.getcwd(), "map2seq_v1-0", "splits", "google_directions.jsonl")


def _normalise_instruction_id(value):
    return str(value).strip() if value is not None else None


def load_google_directions_into_routes(routes_obj, jsonl_file=DEFAULT_GOOGLE_DIRECTIONS_FILE):
    if not os.path.exists(jsonl_file):
        raise FileNotFoundError(f"Google directions JSONL file not found: {jsonl_file}")

    records_by_route_id = {}
    invalid_lines = []

    with open(jsonl_file, "r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            line = line.strip()
            if not line:
                continue

            try:
                record = json.loads(line)
            except json.JSONDecodeError as error:
                invalid_lines.append({
                    "line": line_number,
                    "error": str(error)
                })
                continue

            route_id = _normalise_instruction_id(
                record.get("instructions_id")
            )
            if route_id is not None:
                records_by_route_id[route_id] = record

    loaded_routes = 0
    missing_route_ids = []

    for route in routes_obj.routes:
        route_id = _normalise_instruction_id(route.instructions_id)
        record = records_by_route_id.get(route_id)

        if record is None:
            missing_route_ids.append(route.instructions_id)
            continue

        google_route = record.get("google_route") or {}
        route.google_route_distance_m = google_route.get("distance_m")
        route.google_route_duration_s = google_route.get("duration_s")
        route.google_encoded_polyline = google_route.get("encoded_polyline")
        route.google_directions_steps = (
            record.get("google_directions_steps") or []
        )

        saved_steps_by_id = {
            str(step_data.get("step_id")): step_data
            for step_data in (record.get("route_steps") or [])
            if step_data.get("step_id") is not None
        }

        for route_step in route.routeSteps:
            saved_step = saved_steps_by_id.get(str(route_step.step_id))
            if saved_step is None:
                continue

            route_step.google_direction_step_id = saved_step.get("google_direction_step_id")
            route_step.google_instruction = saved_step.get("google_instruction")
            route_step.google_maneuver = saved_step.get("google_maneuver")
            route_step.google_distance_m = saved_step.get("google_distance_m")
            route_step.google_duration_s = saved_step.get("google_duration_s")

        loaded_routes += 1

    return {
        "jsonl_file": jsonl_file,
        "records_in_file": len(records_by_route_id),
        "loaded_routes": loaded_routes,
        "routes_without_google_data": missing_route_ids,
        "invalid_lines": invalid_lines
    }


def _decode_google_polyline(encoded_polyline):
    if not encoded_polyline:
        return []

    coordinates = []
    index = 0
    latitude = 0
    longitude = 0

    while index < len(encoded_polyline):
        values = []
        for _ in range(2):
            result = 0
            shift = 0

            while True:
                byte = ord(encoded_polyline[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break

            delta = ~(result >> 1) if result & 1 else result >> 1
            values.append(delta)

        latitude += values[0]
        longitude += values[1]
        coordinates.append([latitude / 1e5, longitude / 1e5])

    return coordinates


def _google_route_coordinates(route):
    coordinates = []

    for google_step in getattr(route, "google_directions_steps", []) or []:
        step_coordinates = _decode_google_polyline(google_step.get("encoded_polyline"))

        if not step_coordinates:
            start_lat = google_step.get("start_lat")
            start_lng = google_step.get("start_lng")
            end_lat = google_step.get("end_lat")
            end_lng = google_step.get("end_lng")

            if start_lat is not None and start_lng is not None:
                step_coordinates.append([float(start_lat), float(start_lng)])
            if end_lat is not None and end_lng is not None:
                step_coordinates.append([float(end_lat), float(end_lng)])

        for coordinate in step_coordinates:
            if not coordinates or coordinate != coordinates[-1]:
                coordinates.append(coordinate)

    if not coordinates:
        coordinates = _decode_google_polyline(getattr(route, "google_encoded_polyline", None))

    return coordinates


def create_maps_for_all_routes(
    routes_obj,
    google_jsonl_file=DEFAULT_GOOGLE_DIRECTIONS_FILE,
    output_folder=os.getcwd() + '\\map2seq_v1-0\\splits\\routes_folium',
    open_browser=False
):
    loading_summary = load_google_directions_into_routes(
        routes_obj=routes_obj,
        jsonl_file=google_jsonl_file
    )

    os.makedirs(output_folder, exist_ok=True)
    results = []
    failed_routes = []

    for route_index, route in enumerate(routes_obj.routes, start=1):
        try:
            print(
                f"Creating map {route_index}/{len(routes_obj.routes)}: "
                f"Route {route.instructions_id}"
            )
            result = create_route_map(
                route=route,
                output_folder=output_folder,
                open_browser=open_browser
            )
            results.append(result)
        except Exception as error:
            failed_routes.append({
                "instructions_id": route.instructions_id,
                "error": str(error)
            })
            print(
                f"Map could not be created for route "
                f"{route.instructions_id}: {error}"
            )

    summary = {
        "google_loading": loading_summary,
        "output_folder": output_folder,
        "total_routes": len(routes_obj.routes),
        "created_maps": len(results),
        "failed_maps": len(failed_routes),
        "results": results,
        "failed_routes": failed_routes
    }

    print("\nFinished creating route maps.")
    print(f"Google routes loaded: {loading_summary['loaded_routes']}")
    print(f"Total routes: {summary['total_routes']}")
    print(f"Created maps: {summary['created_maps']}")
    print(f"Failed maps: {summary['failed_maps']}")
    print(f"Output folder: {output_folder}")
    return summary


def create_route_map(
    route,
    output_folder=None,
    open_browser=False
):
    if output_folder is None:
        output_folder = os.path.join(
            os.getcwd(),
            "map2seq_v1-0",
            "evaluation",
            "route_maps"
        )

    os.makedirs(output_folder, exist_ok=True)

    valid_steps = [step for step in route.routeSteps if step.lat is not None and step.lng is not None]

    if not valid_steps:
        raise ValueError(f"Route {route.instructions_id} has no steps with valid coordinates.")

    route_coordinates = [[float(step.lat), float(step.lng)] for step in valid_steps]

    center_lat = sum(coordinate[0] for coordinate in route_coordinates) / len(route_coordinates)
    center_lng = sum(coordinate[1] for coordinate in route_coordinates) / len(route_coordinates)

    route_map = folium.Map(
        location=[center_lat, center_lng],
        zoom_start=17,
        tiles="OpenStreetMap",
        control_scale=True
    )

    route_layer = folium.FeatureGroup(
        name="Route and Steps",
        show=True
    )

    folium.PolyLine(
        locations=route_coordinates,
        weight=5,
        opacity=0.8,
        tooltip=f"Route {route.instructions_id}"
    ).add_to(route_layer)

    google_coordinates = _google_route_coordinates(route)
    if len(google_coordinates) >= 2:
        google_layer = folium.FeatureGroup(
            name="Google Route",
            show=True
        )
        folium.PolyLine(
            locations=google_coordinates,
            color="red",
            weight=5,
            opacity=0.9,
            tooltip=(
                f"Google Route {route.instructions_id} "
                f"({getattr(route, 'google_route_distance_m', None)} m)"
            )
        ).add_to(google_layer)
        google_layer.add_to(route_map)

    for index, step in enumerate(valid_steps):
        landmark_count = len(step.osm_landmarks)

        popup_text = (
            f"<b>Step {step.step_id}</b><br>"
            f"Instructions ID: {route.instructions_id}<br>"
            f"Pano ID: {step.pano_id}<br>"
            f"OSM route node: {step.osm_id}<br>"
            f"Latitude: {float(step.lat):.6f}<br>"
            f"Longitude: {float(step.lng):.6f}<br>"
            f"Landmarks: {landmark_count}"
        )

        is_start = index == 0
        is_end = index == len(valid_steps) - 1

        if is_start:
            folium.Marker(
                location=[step.lat, step.lng],
                tooltip=f"Start – Step {step.step_id}",
                popup=folium.Popup(
                    popup_text,
                    max_width=350
                ),
                icon=folium.Icon(
                    color="green",
                    icon="play"
                )
            ).add_to(route_layer)

        elif is_end:
            folium.Marker(
                location=[step.lat, step.lng],
                tooltip=f"End – Step {step.step_id}",
                popup=folium.Popup(
                    popup_text,
                    max_width=350
                ),
                icon=folium.Icon(
                    color="red",
                    icon="stop"
                )
            ).add_to(route_layer)

        else:
            folium.CircleMarker(
                location=[step.lat, step.lng],
                radius=5,
                weight=2,
                fill=True,
                fill_opacity=0.9,
                tooltip=f"Step {step.step_id}",
                popup=folium.Popup(
                    popup_text,
                    max_width=350
                )
            ).add_to(route_layer)

        folium.Marker(
            location=[step.lat, step.lng],
            icon=folium.DivIcon(
                html=(
                    '<div style="'
                    'font-size: 10px;'
                    'font-weight: bold;'
                    'white-space: nowrap;'
                    'transform: translate(7px, -15px);'
                    '">'
                    f"{step.step_id}"
                    "</div>"
                )
            )
        ).add_to(route_layer)

    route_layer.add_to(route_map)

    category_colors = {
        "amenity": "red",
        "shop": "orange",
        "tourism": "purple",
        "historic": "darkred",
        "leisure": "green",
        "building": "gray",
        "office": "blue",
        "craft": "beige",
        "railway": "darkblue",
        "public_transport": "cadetblue",
        "man_made": "black",
        "natural": "darkgreen",
        "unknown": "lightgray"
    }

    category_layers = {}
    unique_landmarks = {}

    for step in valid_steps:
        for landmark in step.osm_landmarks:
            if landmark.lat is None or landmark.lng is None:
                continue

            if landmark.osm_id is not None:
                landmark_key = (
                    landmark.osm_type,
                    landmark.osm_id
                )
            else:
                landmark_key = (
                    landmark.name,
                    round(float(landmark.lat), 7),
                    round(float(landmark.lng), 7)
                )

            if landmark_key not in unique_landmarks:
                unique_landmarks[landmark_key] = {
                    "landmark": landmark,
                    "step_ids": set()
                }

            unique_landmarks[landmark_key]["step_ids"].add(step.step_id)

    for landmark_information in unique_landmarks.values():
        landmark = landmark_information["landmark"]
        step_ids = landmark_information["step_ids"]

        category = landmark.category or "unknown"
        subcategory = landmark.subcategory or "unknown"
        name = landmark.name or "Unnamed POI"

        if category not in category_layers:
            category_layers[category] = folium.FeatureGroup(
                name=f"POIs: {category}",
                show=True
            )

            category_layers[category].add_to(route_map)

        marker_color = category_colors.get(
            category,
            "lightgray"
        )

        steps_text = ", ".join(
            str(step_id)
            for step_id in sorted(step_ids)
        )

        poi_popup = (
            f"<b>{name}</b><br>"
            f"Category: {category}<br>"
            f"Subcategory: {subcategory}<br>"
            f"OSM type: {landmark.osm_type}<br>"
            f"OSM ID: {landmark.osm_id}<br>"
            f"Latitude: {float(landmark.lat):.6f}<br>"
            f"Longitude: {float(landmark.lng):.6f}<br>"
            f"Found near steps: {steps_text}"
        )

        folium.Marker(
            location=[
                float(landmark.lat),
                float(landmark.lng)
            ],
            tooltip=name,
            popup=folium.Popup(
                poi_popup,
                max_width=400
            ),
            icon=folium.Icon(
                color=marker_color,
                icon="info-sign"
            )
        ).add_to(category_layers[category])

    folium.LayerControl(collapsed=False).add_to(route_map)

    bounds_coordinates = route_coordinates + google_coordinates
    route_map.fit_bounds(
        bounds_coordinates,
        padding=(30, 30)
    )

    output_file = os.path.join(
        output_folder,
        f"route_{route.instructions_id}.html"
    )

    route_map.save(output_file)

    if open_browser:
        import webbrowser

        webbrowser.open("file://" + os.path.abspath(output_file))

    result = {
        "instructions_id": route.instructions_id,
        "output_file": output_file,
        "step_count": len(valid_steps),
        "unique_poi_count": len(unique_landmarks),
        "google_step_count": len(
            getattr(route, "google_directions_steps", []) or []
        ),
        "google_route_plotted": len(google_coordinates) >= 2,
        "categories": sorted(category_layers.keys())
    }

    print(
        f"Route map created: {output_file}\n"
        f"Steps: {result['step_count']}\n"
        f"Unique POIs: {result['unique_poi_count']}"
    )

    return result


def create_all_routes_folium_map(
    routes_obj,
    output_file=os.getcwd() + '\\map2seq_v1-0\\splits\\routes_folium\\ALL_ROUTES.html',
    open_browser=True
):

    import os
    import json
    import webbrowser
    import folium
    from folium import Element

    output_directory = os.path.dirname(output_file)

    if output_directory:
        os.makedirs(
            output_directory,
            exist_ok=True
        )

    routes = getattr(routes_obj, "routes", None)

    if not routes:
        raise ValueError("Routes object has no routes.")

    all_route_coordinates = []
    for route in routes:
        for step in route.routeSteps:
            lat = getattr(step, "lat", None)
            lng = getattr(step, "lng", None)

            if lat is None or lng is None:
                continue

            all_route_coordinates.append([float(lat), float(lng)])

    if not all_route_coordinates:
        raise ValueError("No valid RouteStep-coordinates found.")

    center_lat = sum(
        coordinate[0]
        for coordinate in all_route_coordinates
    ) / len(all_route_coordinates)

    center_lng = sum(
        coordinate[1]
        for coordinate in all_route_coordinates
    ) / len(all_route_coordinates)

    route_map = folium.Map(
        location=[center_lat, center_lng],
        zoom_start=13,
        control_scale=True,
        tiles="OpenStreetMap"
    )

    route_colors = [
        "blue",
        "red",
        "green",
        "purple",
        "orange",
        "darkred",
        "lightred",
        "beige",
        "darkblue",
        "darkgreen",
        "cadetblue",
        "darkpurple",
        "pink",
        "lightblue",
        "lightgreen",
        "gray",
        "black"
    ]

    route_layer_mapping = {}
    sorted_routes = sorted(
        routes,
        key=lambda route: (
            not str(route.instructions_id).isdigit(),
            int(route.instructions_id)
            if str(route.instructions_id).isdigit()
            else str(route.instructions_id)
        )
    )

    for route_index, route in enumerate(sorted_routes):
        route_id = str(route.instructions_id)
        route_color = route_colors[
            route_index % len(route_colors)
        ]

        route_group = folium.FeatureGroup(
            name=f"Route {route_id}",
            show=True
        )

        route_group.add_to(route_map)
        route_layer_mapping[route_id] = (
            route_group.get_name()
        )

        route_coordinates = []
        for step in route.routeSteps:
            lat = getattr(step, "lat", None)
            lng = getattr(step, "lng", None)

            if lat is None or lng is None:
                continue

            route_coordinates.append(
                [float(lat), float(lng)]
            )

        if len(route_coordinates) >= 2:
            folium.PolyLine(
                locations=route_coordinates,
                color=route_color,
                weight=5,
                opacity=0.85,
                tooltip=f"Route {route_id}"
            ).add_to(route_group)

        for step_position, step in enumerate(
            route.routeSteps,
            start=1
        ):
            lat = getattr(step, "lat", None)
            lng = getattr(step, "lng", None)

            if lat is None or lng is None:
                continue

            step_id = getattr(
                step,
                "step_id",
                step_position
            )

            step_popup = f"""
            <div style="min-width: 180px;">
                <strong>Route:</strong> {route_id}<br>
                <strong>Step:</strong> {step_id}<br>
                <strong>Latitude:</strong> {float(lat):.7f}<br>
                <strong>Longitude:</strong> {float(lng):.7f}
            </div>
            """

            folium.CircleMarker(
                location=[float(lat), float(lng)],
                radius=5,
                color=route_color,
                fill=True,
                fill_color=route_color,
                fill_opacity=1.0,
                weight=2,
                tooltip=(
                    f"Route {route_id} – Step {step_id}"
                ),
                popup=folium.Popup(
                    step_popup,
                    max_width=300
                )
            ).add_to(route_group)

            folium.Marker(
                location=[float(lat), float(lng)],
                icon=folium.DivIcon(
                    html=f"""
                    <div style="
                        font-size: 10px;
                        font-weight: bold;
                        color: white;
                        background: {route_color};
                        border: 1px solid white;
                        border-radius: 50%;
                        width: 19px;
                        height: 19px;
                        line-height: 17px;
                        text-align: center;
                        transform: translate(-9px, -9px);
                    ">
                        {step_id}
                    </div>
                    """
                )
            ).add_to(route_group)

    route_map.fit_bounds(
        all_route_coordinates,
        padding=(30, 30)
    )

    route_options = (
        '<option value="all">All routes</option>'
        + "".join(
            f'<option value="{route_id}">'
            f'Route {route_id}'
            f'</option>'
            for route_id in route_layer_mapping
        )
    )

    layer_mapping_json = json.dumps(
        route_layer_mapping,
        ensure_ascii=False
    )

    dropdown_html = f"""
    <style>
        #route-selector-container {{
            position: fixed;
            top: 20px;
            right: 20px;
            z-index: 9999;
            min-width: 220px;
            padding: 12px;
            border: 2px solid rgba(0, 0, 0, 0.2);
            border-radius: 8px;
            background: white;
            font-family: Arial, sans-serif;
            box-shadow: 0 2px 8px rgba(0, 0, 0, 0.2);
        }}

        #route-selector-container label {{
            display: block;
            margin-bottom: 6px;
            font-size: 14px;
            font-weight: bold;
        }}

        #route-selector {{
            width: 100%;
            padding: 8px;
            border: 1px solid #aaa;
            border-radius: 5px;
            background: white;
            font-size: 14px;
        }}

        #route-selection-info {{
            margin-top: 8px;
            color: #555;
            font-size: 12px;
        }}
    </style>

    <div id="route-selector-container">
        <label for="route-selector">
            Select route
        </label>

        <select id="route-selector">
            {route_options}
        </select>

        <div id="route-selection-info">
            Showing all routes and POIs
        </div>
    </div>

    <script>
        document.addEventListener(
            "DOMContentLoaded",
            function() {{
                const mapObject = {route_map.get_name()};
                const routeLayers = {layer_mapping_json};
                const routeSelector =
                    document.getElementById(
                        "route-selector"
                    );
                const selectionInfo =
                    document.getElementById(
                        "route-selection-info"
                    );

                function getLeafletLayer(variableName) {{
                    return window[variableName];
                }}

                function showAllRoutes() {{
                    Object.entries(routeLayers)
                        .forEach(
                            ([routeId, variableName]) => {{
                                const layer =
                                    getLeafletLayer(
                                        variableName
                                    );
                                if (
                                    layer
                                    && !mapObject.hasLayer(layer)
                                ) {{
                                    layer.addTo(mapObject);
                                }}
                            }}
                        );

                    selectionInfo.textContent =
                        "Showing all routes and POIs";
                }}

                function showSingleRoute(
                    selectedRouteId
                ) {{
                    Object.entries(routeLayers)
                        .forEach(
                            ([routeId, variableName]) => {{
                                const layer =
                                    getLeafletLayer(
                                        variableName
                                    );
                                if (!layer) {{
                                    return;
                                }}

                                if (
                                    routeId
                                    === selectedRouteId
                                ) {{
                                    if (
                                        !mapObject.hasLayer(layer)
                                    ) {{
                                        layer.addTo(mapObject);
                                    }}
                                }} else {{
                                    if (
                                        mapObject.hasLayer(layer)
                                    ) {{
                                        mapObject.removeLayer(
                                            layer
                                        );
                                    }}
                                }}
                            }}
                        );

                    selectionInfo.textContent =
                        "Showing Route "
                        + selectedRouteId
                        + " and its POIs";
                }}

                routeSelector.addEventListener(
                    "change",
                    function() {{

                        const selectedValue =
                            routeSelector.value;

                        if (selectedValue === "all") {{
                            showAllRoutes();
                        }} else {{
                            showSingleRoute(
                                selectedValue
                            );
                        }}
                    }}
                );
            }}
        );
    </script>
    """

    route_map.get_root().html.add_child(
        Element(dropdown_html)
    )

    folium.LayerControl(
        collapsed=True
    ).add_to(route_map)

    route_map.save(output_file)
    absolute_output_file = os.path.abspath(
        output_file
    )

    print("\nAll-routes Folium map created.")
    print(f"HTML file: {absolute_output_file}")
    print(f"Number of routes: {len(routes)}")

    if open_browser:
        webbrowser.open(
            "file://" + absolute_output_file
        )

    return {
        "output_file": absolute_output_file,
        "route_count": len(routes),
        "route_ids": list(
            route_layer_mapping.keys()
        )
    }


def create_interactive_landmark_dashboard(
    routes_obj,
    output_file=os.getcwd() + '\\map2seq_v1-0\\splits\\routes_dashboard\\routes_dashboard.html',
    open_browser=True
):

    import os
    import json
    from collections import Counter, defaultdict
    import plotly.graph_objects as go

    output_directory = os.path.dirname(output_file)

    if output_directory:
        os.makedirs(output_directory, exist_ok=True)

    if not hasattr(routes_obj, "routes") or not routes_obj.routes:
        raise ValueError("Route object has no routes.")

    dashboard_data = {}
    all_routes_unique_landmarks = {}
    total_step_count = 0

    for route in routes_obj.routes:
        instructions_id = str(route.instructions_id)
        unique_landmarks = {}

        for step in route.routeSteps:
            landmarks = getattr(step, "osm_landmarks", []) or []

            for landmark in landmarks:
                osm_id = getattr(landmark, "osm_id", None)
                osm_type = getattr(landmark, "osm_type", None)
                name = getattr(landmark, "name", None)
                lat = getattr(landmark, "lat", None)
                lng = getattr(landmark, "lng", None)
                category = getattr(landmark, "category", None)
                subcategory = getattr(
                    landmark,
                    "subcategory",
                    None
                )
                tags = getattr(landmark, "tags", {}) or {}
                category = category or "unknown"

                if not subcategory and isinstance(tags, dict):
                    subcategory = tags.get(category)

                subcategory = subcategory or "unknown"
                name = name or "Unnamed POI"

                if osm_id is not None:
                    landmark_key = (
                        str(osm_type),
                        str(osm_id)
                    )

                elif lat is not None and lng is not None:
                    landmark_key = (
                        name,
                        round(float(lat), 7),
                        round(float(lng), 7)
                    )

                else:
                    landmark_key = (
                        name,
                        category,
                        subcategory
                    )

                if landmark_key not in unique_landmarks:
                    unique_landmarks[landmark_key] = {
                        "name": name,
                        "category": category,
                        "subcategory": subcategory,
                        "osm_type": osm_type or "",
                        "osm_id": (
                            osm_id
                            if osm_id is not None
                            else ""
                        ),
                        "lat": (
                            lat
                            if lat is not None
                            else ""
                        ),
                        "lng": (
                            lng
                            if lng is not None
                            else ""
                        ),
                        "steps": set(),
                        "routes": {instructions_id},
                        "tags": tags
                    }

                unique_landmarks[landmark_key]["steps"].add(
                    step.step_id
                )

                if landmark_key not in all_routes_unique_landmarks:
                    all_routes_unique_landmarks[landmark_key] = {
                        "name": name,
                        "category": category,
                        "subcategory": subcategory,
                        "osm_type": osm_type or "",
                        "osm_id": (
                            osm_id
                            if osm_id is not None
                            else ""
                        ),
                        "lat": (
                            lat
                            if lat is not None
                            else ""
                        ),
                        "lng": (
                            lng
                            if lng is not None
                            else ""
                        ),
                        "steps": set(),
                        "routes": set(),
                        "tags": tags
                    }

                all_routes_unique_landmarks[
                    landmark_key
                ]["steps"].add(step.step_id)

                all_routes_unique_landmarks[
                    landmark_key
                ]["routes"].add(instructions_id)

        landmark_rows = []

        for landmark_data in unique_landmarks.values():
            landmark_rows.append({
                "name": landmark_data["name"],
                "category": landmark_data["category"],
                "subcategory": landmark_data["subcategory"],
                "osm_type": landmark_data["osm_type"],
                "osm_id": landmark_data["osm_id"],
                "lat": landmark_data["lat"],
                "lng": landmark_data["lng"],
                "steps": ", ".join(
                    str(step_id)
                    for step_id in sorted(
                        landmark_data["steps"],
                        key=lambda value: str(value)
                    )
                ),
                "routes": instructions_id,
                "tags": landmark_data["tags"]
            })

        landmark_rows.sort(
            key=lambda item: (
                str(item["category"]).lower(),
                str(item["subcategory"]).lower(),
                str(item["name"]).lower()
            )
        )

        category_counter = Counter(
            landmark["category"]
            for landmark in landmark_rows
        )

        subcategory_counter = Counter(
            landmark["subcategory"]
            for landmark in landmark_rows
        )

        category_subcategory_counter = defaultdict(Counter)

        for landmark in landmark_rows:
            category_subcategory_counter[
                landmark["category"]
            ][landmark["subcategory"]] += 1

        dashboard_data[instructions_id] = {
            "instructions_id": instructions_id,
            "route_count": 1,
            "step_count": len(route.routeSteps),
            "landmark_count": len(landmark_rows),

            "categories": dict(
                sorted(
                    category_counter.items(),
                    key=lambda item: (
                        -item[1],
                        item[0]
                    )
                )
            ),

            "subcategories": dict(
                sorted(
                    subcategory_counter.items(),
                    key=lambda item: (
                        -item[1],
                        item[0]
                    )
                )
            ),

            "category_subcategories": {
                category: dict(
                    sorted(
                        subcategories.items(),
                        key=lambda item: (
                            -item[1],
                            item[0]
                        )
                    )
                )
                for category, subcategories
                in sorted(
                    category_subcategory_counter.items()
                )
            },

            "landmarks": landmark_rows
        }

        total_step_count += len(route.routeSteps)

    all_landmark_rows = []
    for landmark_data in all_routes_unique_landmarks.values():
        all_landmark_rows.append({
            "name": landmark_data["name"],
            "category": landmark_data["category"],
            "subcategory": landmark_data["subcategory"],
            "osm_type": landmark_data["osm_type"],
            "osm_id": landmark_data["osm_id"],
            "lat": landmark_data["lat"],
            "lng": landmark_data["lng"],
            "steps": ", ".join(
                str(step_id)
                for step_id in sorted(
                    landmark_data["steps"],
                    key=lambda value: str(value)
                )
            ),
            "routes": ", ".join(
                sorted(
                    landmark_data["routes"],
                    key=lambda value: (
                        not str(value).isdigit(),
                        int(value)
                        if str(value).isdigit()
                        else str(value)
                    )
                )
            ),
            "tags": landmark_data["tags"]
        })

    all_landmark_rows.sort(
        key=lambda item: (
            str(item["category"]).lower(),
            str(item["subcategory"]).lower(),
            str(item["name"]).lower()
        )
    )

    all_category_counter = Counter(
        landmark["category"]
        for landmark in all_landmark_rows
    )

    all_subcategory_counter = Counter(
        landmark["subcategory"]
        for landmark in all_landmark_rows
    )

    all_category_subcategory_counter = defaultdict(Counter)

    for landmark in all_landmark_rows:
        all_category_subcategory_counter[
            landmark["category"]
        ][landmark["subcategory"]] += 1

    dashboard_data["all"] = {
        "instructions_id": "All routes",
        "route_count": len(routes_obj.routes),
        "step_count": total_step_count,
        "landmark_count": len(all_landmark_rows),

        "categories": dict(
            sorted(
                all_category_counter.items(),
                key=lambda item: (
                    -item[1],
                    item[0]
                )
            )
        ),

        "subcategories": dict(
            sorted(
                all_subcategory_counter.items(),
                key=lambda item: (
                    -item[1],
                    item[0]
                )
            )
        ),

        "category_subcategories": {
            category: dict(
                sorted(
                    subcategories.items(),
                    key=lambda item: (
                        -item[1],
                        item[0]
                    )
                )
            )
            for category, subcategories
            in sorted(
                all_category_subcategory_counter.items()
            )
        },

        "landmarks": all_landmark_rows
    }

    route_ids = sorted(
        [
            route_id
            for route_id in dashboard_data.keys()
            if route_id != "all"
        ],
        key=lambda value: (
            not value.isdigit(),
            int(value) if value.isdigit() else value
        )
    )

    first_route_id = "all"
    first_route = dashboard_data[first_route_id]

    category_names = list(
        first_route["categories"].keys()
    )

    category_values = list(
        first_route["categories"].values()
    )

    figure = go.Figure(
        data=[
            go.Bar(
                x=category_names,
                y=category_values,
                name="Categories"
            )
        ]
    )

    figure.update_layout(
        title="Landmark categories – All routes",
        xaxis_title="Category",
        yaxis_title="Number of unique POIs",
        template="plotly_white",
        margin=dict(
            l=60,
            r=30,
            t=70,
            b=120
        )
    )

    plot_html = figure.to_html(
        full_html=False,
        include_plotlyjs=True,
        div_id="category-chart"
    )

    dashboard_json = json.dumps(
        dashboard_data,
        ensure_ascii=False
    ).replace("</", "<\\/")

    route_options = (
        '<option value="all">All routes</option>\n'
        + "\n".join(
            (
                f'<option value="{route_id}">'
                f'Route {route_id}'
                f'</option>'
            )
            for route_id in route_ids
        )
    )

    html_content = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">

    <meta
        name="viewport"
        content="width=device-width, initial-scale=1.0"
    >

    <title>OSM Landmark Dashboard</title>

    <style>
        * {{
            box-sizing: border-box;
        }}

        body {{
            margin: 0;
            padding: 24px;
            font-family: Arial, Helvetica, sans-serif;
            color: #222;
            background: #f4f6f8;
        }}

        .container {{
            max-width: 1500px;
            margin: 0 auto;
        }}

        h1 {{
            margin-top: 0;
            margin-bottom: 8px;
        }}

        .subtitle {{
            color: #666;
            margin-top: 0;
            margin-bottom: 24px;
        }}

        .controls {{
            margin-bottom: 20px;
            padding: 18px;
            border-radius: 10px;
            background: white;
        }}

        .control-item {{
            max-width: 400px;
        }}

        label {{
            display: block;
            margin-bottom: 6px;
            font-weight: bold;
        }}

        select {{
            width: 100%;
            padding: 10px 12px;
            border: 1px solid #c8ced6;
            border-radius: 6px;
            font-size: 15px;
            background: white;
        }}

        .metrics {{
            display: grid;
            grid-template-columns:
                repeat(5, minmax(150px, 1fr));
            gap: 14px;
            margin-bottom: 20px;
        }}

        .metric {{
            padding: 18px;
            border-radius: 10px;
            background: white;
        }}

        .metric-label {{
            color: #666;
            font-size: 14px;
        }}

        .metric-value {{
            margin-top: 6px;
            font-size: 27px;
            font-weight: bold;
        }}

        .charts {{
            display: grid;
            grid-template-columns:
                repeat(2, minmax(0, 1fr));
            gap: 20px;
            margin-bottom: 20px;
        }}

        .panel {{
            padding: 18px;
            border-radius: 10px;
            background: white;
        }}

        .panel h2 {{
            margin-top: 0;
            font-size: 19px;
        }}

        .chart {{
            width: 100%;
            min-height: 430px;
        }}

        .subcategory-section {{
            margin-bottom: 20px;
        }}

        .category-group {{
            margin-bottom: 14px;
            border: 1px solid #dce1e6;
            border-radius: 8px;
            overflow: hidden;
        }}

        .category-header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            width: 100%;
            padding: 12px 14px;
            border: none;
            font-size: 15px;
            font-weight: bold;
            text-align: left;
            cursor: pointer;
            background: #eef2f5;
        }}

        .category-content {{
            display: none;
            padding: 10px 14px;
            background: white;
        }}

        .category-content.open {{
            display: block;
        }}

        .subcategory-row {{
            display: flex;
            justify-content: space-between;
            gap: 20px;
            padding: 6px 0;
            border-bottom: 1px solid #eee;
        }}

        .subcategory-row:last-child {{
            border-bottom: none;
        }}

        .table-wrapper {{
            width: 100%;
            overflow-x: auto;
        }}

        table {{
            width: 100%;
            border-collapse: collapse;
            background: white;
        }}

        th,
        td {{
            padding: 10px 12px;
            border-bottom: 1px solid #e3e7eb;
            text-align: left;
            vertical-align: top;
            white-space: nowrap;
        }}

        th {{
            position: sticky;
            top: 0;
            cursor: pointer;
            background: #eef2f5;
        }}

        tbody tr:hover {{
            background: #f5f8fa;
        }}

        .empty-message {{
            padding: 20px;
            color: #666;
            text-align: center;
        }}

        @media (max-width: 1000px) {{
            .charts,
            .metrics {{
                grid-template-columns: 1fr;
            }}

            body {{
                padding: 12px;
            }}
        }}
    </style>
</head>

<body>
<div class="container">

    <h1>OSM Landmark Dashboard</h1>

    <p class="subtitle">
        Categories, subcategories and individual POIs per route
    </p>

    <section class="controls">
        <div class="control-item">
            <label for="route-select">
                Select route
            </label>

            <select id="route-select">
                {route_options}
            </select>
        </div>
    </section>

    <section class="metrics">
        <div class="metric">
            <div class="metric-label">
                Selection
            </div>

            <div
                class="metric-value"
                id="metric-route"
            ></div>
        </div>

        <div class="metric">
            <div class="metric-label">
                Routes
            </div>

            <div
                class="metric-value"
                id="metric-routes"
            ></div>
        </div>

        <div class="metric">
            <div class="metric-label">
                Route steps
            </div>

            <div
                class="metric-value"
                id="metric-steps"
            ></div>
        </div>

        <div class="metric">
            <div class="metric-label">
                Unique POIs
            </div>

            <div
                class="metric-value"
                id="metric-pois"
            ></div>
        </div>

        <div class="metric">
            <div class="metric-label">
                Categories
            </div>

            <div
                class="metric-value"
                id="metric-categories"
            ></div>
        </div>
    </section>

    <section class="charts">
        <div class="panel">
            <h2>Categories</h2>

            <div id="category-chart-container">
                {plot_html}
            </div>
        </div>

        <div class="panel">
            <h2>Subcategories</h2>

            <div
                id="subcategory-chart"
                class="chart"
            ></div>
        </div>
    </section>

    <section class="panel subcategory-section">
        <h2>Subcategories grouped by category</h2>

        <div id="category-subcategory-list"></div>
    </section>

    <section class="panel">
        <h2>
            POI details
            <span id="visible-count"></span>
        </h2>

        <div class="table-wrapper">
            <table id="landmark-table">
                <thead>
                    <tr>
                        <th data-key="name">Name</th>
                        <th data-key="category">Category</th>
                        <th data-key="subcategory">Subcategory</th>
                        <th data-key="osm_type">OSM type</th>
                        <th data-key="osm_id">OSM ID</th>
                        <th data-key="lat">Latitude</th>
                        <th data-key="lng">Longitude</th>
                        <th data-key="routes">Routes</th>
                        <th data-key="steps">Nearby steps</th>
                    </tr>
                </thead>

                <tbody id="landmark-table-body"></tbody>
            </table>
        </div>
    </section>

</div>

<script>
    const dashboardData = {dashboard_json};

    const routeSelect =
        document.getElementById("route-select");

    const tableBody =
        document.getElementById("landmark-table-body");

    const visibleCount =
        document.getElementById("visible-count");

    let currentLandmarks = [];
    let sortKey = "name";
    let sortAscending = true;

    function escapeHtml(value) {{
        return String(value ?? "")
            .replaceAll("&", "&amp;")
            .replaceAll("<", "&lt;")
            .replaceAll(">", "&gt;")
            .replaceAll('"', "&quot;")
            .replaceAll("'", "&#039;");
    }}

    function updateMetrics(routeData) {{
        document.getElementById("metric-route")
            .textContent = routeData.instructions_id;

        document.getElementById("metric-routes")
            .textContent = routeData.route_count;

        document.getElementById("metric-steps")
            .textContent = routeData.step_count;

        document.getElementById("metric-pois")
            .textContent = routeData.landmark_count;

        document.getElementById("metric-categories")
            .textContent =
                Object.keys(routeData.categories).length;
    }}

    function updateCategoryChart(routeData) {{
        const categories =
            Object.entries(routeData.categories);

        Plotly.react(
            "category-chart",
            [{{
                type: "bar",
                x: categories.map(item => item[0]),
                y: categories.map(item => item[1]),
                hovertemplate:
                    "%{{x}}: %{{y}} POIs<extra></extra>"
            }}],
            {{
                title:
                    "Landmark categories – "
                    + routeData.instructions_id,

                xaxis: {{
                    title: "Category",
                    automargin: true
                }},

                yaxis: {{
                    title: "Number of unique POIs"
                }},

                margin: {{
                    l: 60,
                    r: 25,
                    t: 60,
                    b: 100
                }}
            }},
            {{
                responsive: true,
                displaylogo: false
            }}
        );
    }}
    
    function updateSubcategoryChart(routeData) {{
        const subcategories =
            Object.entries(routeData.subcategories);

        Plotly.react(
            "subcategory-chart",
            [{{
                type: "bar",
                orientation: "h",
                x: subcategories
                    .map(item => item[1])
                    .reverse(),

                y: subcategories
                    .map(item => item[0])
                    .reverse(),

                hovertemplate:
                    "%{{y}}: %{{x}} POIs<extra></extra>"
            }}],
            {{
                title:
                    "Landmark subcategories – "
                    + routeData.instructions_id,

                xaxis: {{
                    title: "Number of unique POIs"
                }},

                yaxis: {{
                    automargin: true
                }},

                margin: {{
                    l: 150,
                    r: 25,
                    t: 60,
                    b: 60
                }}
            }},
            {{
                responsive: true,
                displaylogo: false
            }}
        );
    }}

    function updateCategorySubcategoryList(routeData) {{
        const container = document.getElementById(
            "category-subcategory-list"
        );

        container.innerHTML = "";

        const categoryEntries = Object.entries(
            routeData.category_subcategories
        );

        if (categoryEntries.length === 0) {{
            container.innerHTML =
                '<div class="empty-message">'
                + "No categories found."
                + "</div>";

            return;
        }}

        categoryEntries.forEach(
            ([category, subcategories], index) => {{

                const group =
                    document.createElement("div");

                group.className = "category-group";

                const header =
                    document.createElement("button");

                header.type = "button";
                header.className = "category-header";

                const total = Object.values(subcategories)
                    .reduce(
                        (sum, count) => sum + count,
                        0
                    );

                header.innerHTML =
                    "<span>"
                    + escapeHtml(category)
                    + "</span>"
                    + "<span>"
                    + total
                    + " POIs</span>";

                const content =
                    document.createElement("div");

                content.className = "category-content";

                if (index === 0) {{
                    content.classList.add("open");
                }}

                Object.entries(subcategories)
                    .forEach(([subcategory, count]) => {{
                        const row =
                            document.createElement("div");

                        row.className =
                            "subcategory-row";

                        row.innerHTML =
                            "<span>"
                            + escapeHtml(subcategory)
                            + "</span>"
                            + "<strong>"
                            + count
                            + "</strong>";

                        content.appendChild(row);
                    }});

                header.addEventListener(
                    "click",
                    () => {{
                        content.classList.toggle("open");
                    }}
                );

                group.appendChild(header);
                group.appendChild(content);
                container.appendChild(group);
            }}
        );
    }}

    function getSortedLandmarks() {{
        const sortedLandmarks =
            currentLandmarks.slice();

        sortedLandmarks.sort((first, second) => {{
            const firstValue =
                first[sortKey] ?? "";

            const secondValue =
                second[sortKey] ?? "";

            const comparison = String(firstValue)
                .localeCompare(
                    String(secondValue),
                    undefined,
                    {{
                        numeric: true,
                        sensitivity: "base"
                    }}
                );

            return sortAscending
                ? comparison
                : -comparison;
        }});

        return sortedLandmarks;
    }}

    function renderTable() {{
        const landmarks =
            getSortedLandmarks();

        tableBody.innerHTML = "";

        visibleCount.textContent =
            "(" + landmarks.length + ")";

        if (landmarks.length === 0) {{
            const row = document.createElement("tr");

            row.innerHTML =
                '<td colspan="9" class="empty-message">'
                + "No POIs found."
                + "</td>";

            tableBody.appendChild(row);
            return;
        }}

        landmarks.forEach(landmark => {{
            const row = document.createElement("tr");

            row.innerHTML = `
                <td>${{escapeHtml(landmark.name)}}</td>
                <td>${{escapeHtml(landmark.category)}}</td>
                <td>${{escapeHtml(landmark.subcategory)}}</td>
                <td>${{escapeHtml(landmark.osm_type)}}</td>
                <td>${{escapeHtml(landmark.osm_id)}}</td>
                <td>${{escapeHtml(landmark.lat)}}</td>
                <td>${{escapeHtml(landmark.lng)}}</td>
                <td>${{escapeHtml(landmark.routes)}}</td>
                <td>${{escapeHtml(landmark.steps)}}</td>
            `;

            tableBody.appendChild(row);
        }});
    }}

    function updateDashboard() {{
        const selectedRouteId =
            routeSelect.value;

        const routeData =
            dashboardData[selectedRouteId];

        currentLandmarks =
            routeData.landmarks.slice();

        updateMetrics(routeData);
        updateCategoryChart(routeData);
        updateSubcategoryChart(routeData);
        updateCategorySubcategoryList(routeData);
        renderTable();
    }}

    routeSelect.addEventListener(
        "change",
        updateDashboard
    );

    document
        .querySelectorAll(
            "#landmark-table th[data-key]"
        )
        .forEach(header => {{
            header.addEventListener(
                "click",
                () => {{
                    const newSortKey =
                        header.dataset.key;

                    if (sortKey === newSortKey) {{
                        sortAscending =
                            !sortAscending;
                    }} else {{
                        sortKey = newSortKey;
                        sortAscending = true;
                    }}

                    renderTable();
                }}
            );
        }});

    updateDashboard();
</script>

</body>
</html>
"""

    with open(
        output_file,
        "w",
        encoding="utf-8"
    ) as html_file:
        html_file.write(html_content)

    if open_browser:
        import webbrowser

        webbrowser.open(
            "file://" + os.path.abspath(output_file)
        )

    summary = {
        "output_file": output_file,
        "route_count": len(routes_obj.routes),
        "all_routes_unique_pois": len(
            all_landmark_rows
        )
    }

    print("\nInteractive landmark dashboard created.")
    print(f"HTML file: {output_file}")
    print(f"Routes: {summary['route_count']}")
    print(
        "Unique POIs across all routes: "
        f"{summary['all_routes_unique_pois']}"
    )

    return summary