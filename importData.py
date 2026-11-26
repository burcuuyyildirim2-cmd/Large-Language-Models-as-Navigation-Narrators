import json
import os


class ImportData:
    def __init__(self):
        self.path_splits = os.getcwd() + '\\map2seq_v1-0\\splits\\'
        self.path_graph = os.getcwd() + '\\map2seq_v1-0\\osm\\graph\\'

        self.test_seen_200 = None
        self.nodes = {}

        self.importJson()

    def importJson(self):
        fullPath = self.path_splits + 'test_seen_200.json'
        with open(fullPath) as json_file:
            self.test_seen_200 = json.load(json_file)

        fullPath = self.path_graph + 'nodes.txt'
        with open(fullPath, "r", encoding="utf-8") as f:
            for line in f:
                parts = line.strip().split(",")
                node_id = parts[0]
                lat = float(parts[1])
                lon = float(parts[2])
                self.nodes[node_id] = (lat, lon)
