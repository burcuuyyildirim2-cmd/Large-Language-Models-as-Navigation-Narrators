import ApiCodes
import os
import math
import json
import requests
from pathlib import Path


API_KEY = ApiCodes.API_KEY_GOOGLE
BASE_FOLDER = (Path.cwd() / "map2seq_v1-0" / "splits" / "routes_view_image")
STREETVIEW_URL = "https://maps.googleapis.com/maps/api/streetview"
METADATA_URL = "https://maps.googleapis.com/maps/api/streetview/metadata"

HEADING_OFFSET = 0


def calculate_heading(lat1, lon1, lat2, lon2):
    lat1 = math.radians(float(lat1))
    lat2 = math.radians(float(lat2))
    dlon = math.radians(float(lon2) - float(lon1))

    x = math.sin(dlon) * math.cos(lat2)
    y = (math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon))

    heading = math.degrees(math.atan2(x, y))
    return (heading + 360) % 360


def check_pano_metadata(pano_id):
    params = {"pano": pano_id, "key": API_KEY}
    response = requests.get(METADATA_URL, params=params)
    response.raise_for_status()
    return response.json()


def download_pano_image(pano_id, heading, output_file, fov=90, pitch=0):
    params = {
        "size": "640x640",
        "pano": pano_id,
        "heading": heading,
        "fov": fov,
        "pitch": pitch,
        "key": API_KEY
    }

    response = requests.get(STREETVIEW_URL, params=params)
    response.raise_for_status()

    with open(output_file, "wb") as f:
        f.write(response.content)


def calculate_step_heading(route, i):
    steps = route.routeSteps

    if i >= len(steps) - 1:
        return route.initial_heading or 0

    step = steps[i]
    next_step = steps[i + 1]

    if step.lat is None or step.lng is None or next_step.lat is None or next_step.lng is None:
        return route.initial_heading or 0

    return calculate_heading(
        step.lat,
        step.lng,
        next_step.lat,
        next_step.lng
    )


def saveImages(routesObj, max_routes=1):
    routes = routesObj.routes[:max_routes]

    for route_index, route in enumerate(routes, start=1):
        instruction_id = route.instructions_id

        folder = os.path.join(BASE_FOLDER, str(instruction_id))
        os.makedirs(folder, exist_ok=True)

        for i, step in enumerate(route.routeSteps):
            try:
                if step.pano_id is None:
                    print(f"Skipped step {step.step_id}: no pano_id")
                    continue

                heading = calculate_step_heading(route, i)
                heading = (heading + HEADING_OFFSET) % 360
                step.heading = heading

                metadata = check_pano_metadata(step.pano_id)
                step.metadata = metadata

                metadata_file = os.path.join(
                    folder,
                    f"{step.pano_id}_metadata.json"
                )

                with open(metadata_file, "w", encoding="utf-8") as f:
                    json.dump(metadata, f, indent=4, ensure_ascii=False)

                if metadata.get("status") != "OK":
                    print(
                        f"Skipped: {step.pano_id}, "
                        f"status: {metadata.get('status')}"
                    )
                    continue

                output_file = os.path.join(folder, f"{step.pano_id}.png")

                download_pano_image(
                    pano_id=step.pano_id,
                    heading=heading,
                    output_file=output_file,
                    fov=90,
                    pitch=0
                )

                step.image_path = output_file

                print(
                    f"saved: {output_file} | "
                    f"heading: {round(heading, 2)} | "
                    f"date: {metadata.get('date')}"
                )

            except Exception as e:
                print(
                    f"error: step={step.step_id}, "
                    f"pano_id={step.pano_id}, error={e}"
                )
                continue