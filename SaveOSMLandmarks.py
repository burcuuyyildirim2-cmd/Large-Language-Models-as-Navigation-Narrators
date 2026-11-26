import json
import time
from pathlib import Path
import requests
from Models import Landmark


OVERPASS_URL = "https://overpass-api.de/api/interpreter"
ATTIC_DATE = "2017-12-31T23:59:59Z"
OUTPUT_FILE = (Path.cwd() / "map2seq_v1-0" / "splits" / "osm_landmarks_2017.jsonl")


def getLandmarks(lat, lng, radius=30):
    query = f"""
    [date:"{ATTIC_DATE}"][out:json][timeout:60];
    (
      node(around:{radius},{lat},{lng})["name"];
      way(around:{radius},{lat},{lng})["name"];
      relation(around:{radius},{lat},{lng})["name"];
    );
    out center tags;
    """

    headers = {
        "Accept": "application/json",
        "Content-Type": "text/plain",
        "User-Agent": (
            "TUM-Master-Thesis-OSM-Landmarks/1.0 "
            "(mail@gmail.com)"
        ),
        "Referer": "https://www.tum.de/",
    }

    response = requests.post(
        OVERPASS_URL,
        data=query.encode("utf-8"),
        headers=headers,
        timeout=120,
    )

    if response.status_code != 200:
        print(response.text[:1000])

    response.raise_for_status()
    data = response.json()

    landmarks = []

    interesting_tags = [
        "amenity",
        "shop",
        "tourism",
        "historic",
        "leisure",
        "building",
        "office",
        "craft",
        "railway",
        "public_transport",
        "man_made",
        "natural",
    ]

    for element in data.get("elements", []):
        tags = element.get("tags", {})

        if not any(tag in tags for tag in interesting_tags):
            continue

        landmark = Landmark()
        landmark.osm_id = element.get("id")
        landmark.osm_type = element.get("type")
        landmark.name = tags.get("name")

        if element.get("type") == "node":
            landmark.lat = element.get("lat")
            landmark.lng = element.get("lon")
        else:
            center = element.get("center", {})
            landmark.lat = center.get("lat")
            landmark.lng = center.get("lon")

        for tag in interesting_tags:
            if tag in tags:
                landmark.category = tag
                landmark.subcategory = tags.get(tag)
                break

        landmark.tags = tags
        landmarks.append(landmark)

    return landmarks


def append_step_landmarks_to_jsonl(
    route,
    step,
    landmarks,
    radius,
    attic_date,
    output_file=OUTPUT_FILE,
):

    record = {
        "instructions_id": route.instructions_id,
        "step_id": step.step_id,
        "pano_id": step.pano_id,
        "osm_id": step.osm_id,
        "lat": step.lat,
        "lng": step.lng,
        "radius_m": radius,
        "attic_date": attic_date,
        "landmark_count": len(landmarks),
        "landmarks": [
            {
                "osm_id": landmark.osm_id,
                "osm_type": landmark.osm_type,
                "name": landmark.name,
                "lat": landmark.lat,
                "lng": landmark.lng,
                "category": landmark.category,
                "subcategory": landmark.subcategory,
                "tags": landmark.tags,
            }
            for landmark in landmarks
        ],
    }

    output_file = Path(output_file)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    with output_file.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")


def saveOSMLandmarks(
    routesObj,
    max_routes=1,
    radius=30,
    output_file=OUTPUT_FILE,
):

    routes = routesObj.routes[:max_routes]
    print("Collecting historical OSM landmarks...")

    for route in routes:
        print(f"\nRoute {route.instructions_id}")

        for step in route.routeSteps:
            if step.lat is None or step.lng is None:
                print(
                    f"Step {step.step_id}: skipped because coordinates are missing"
                )
                continue

            try:
                landmarks = getLandmarks(
                    step.lat,
                    step.lng,
                    radius,
                )

                append_step_landmarks_to_jsonl(
                    route=route,
                    step=step,
                    landmarks=landmarks,
                    radius=radius,
                    attic_date=ATTIC_DATE,
                    output_file=output_file,
                )

                print(
                    f"Step {step.step_id}: "
                    f"{len(landmarks)} landmarks"
                )

                time.sleep(15)

            except Exception as error:
                print(f"Error in step {step.step_id}: {error}")