import importData
import Routes

import SaveOSMLandmarks
import SaveStreetViewImage
import SaveGoogleDirections

import DataLoader
import routeOrganizer
import Visualization as EV

import LLMInstruction

# -------------------------------------------------------------------------------------
# MAIN FILE
# Large Language Models as Navigation Narrators:
# A Comparison of Landmark Selection in Human-Written and LLM-Generated Instructions
# Editor: Burcu Yildirim
# -------------------------------------------------------------------------------------


# ---------- USER INPUT ----------
checkIndividualRouteID = False      # number of instructionID or "False"
runSaveOSMLandmarks = False         # first run --> True
runSaveStreetViewImage = False      # first run --> True
runSaveGoogleDirections = False     # first run --> True
CreateFolium = False
# ---------- END USER INPUT ----------


# ---------- IMPORT map2seq_v1 DATASET ----------
importDataObj = importData.ImportData()
routesObj = Routes.Routes(importDataObj)

# ---------- Optional: use individual route only ----------
if checkIndividualRouteID is not False:
    routesObj.routes = [r for r in routesObj.routes if r.instructions_id == checkIndividualRouteID]

# ---------- for first run: get external Data ----------
if runSaveOSMLandmarks:
    SaveOSMLandmarks.saveOSMLandmarks(routesObj, max_routes=200, radius=30)
if runSaveStreetViewImage:
    SaveStreetViewImage.saveImages(routesObj, max_routes=200)
if runSaveGoogleDirections:
    SaveGoogleDirections.save_google_directions(routes_obj=routesObj, max_routes=200)

# ---------- DATA LOADER ----------
# import saved data back to program
loader = DataLoader.DataLoader(routesObj)
loader.load_all()

# ---------- ORGANIZE DATA ----------
routesObj.organizeLandmarksAndSteps()
# only routes that have Images and working Google steps
routesObj.routes = routeOrganizer.getTrueRoutes(routesObj)

# ---------- Create Folium ----------
if CreateFolium:
    # html-file for individual route
    summary_folium = EV.create_maps_for_all_routes(routes_obj=routesObj)
    # for all routes in one html-file
    summary_folium_all = EV.create_all_routes_folium_map(routes_obj=routesObj)

# ---------- LLM ----------
processed_routes = LLMInstruction.setInstructions_openAi(routesObj, max_routes=200)
