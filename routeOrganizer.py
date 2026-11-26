
RouteIDsStreetViewOk = [1512, 1543, 1625, 1797, 2223, 2248, 2292, 2299, 2341, 2478, 2553, 2715, 2784, 2832, 2837, 2897, 3007, 3070, 3074, 3336, 3346, 3450, 3578, 3764, 3782, 3958, 4059, 4068, 4077, 4117, 4130, 4214, 4224, 4460, 4688, 4762, 4788, 4816, 4920, 5002, 5086, 5102, 5138, 5144, 5261, 5647, 5698, 5741, 5860, 5945, 6119, 6220, 6270, 6272, 6415, 6448, 6455, 6479, 6871, 6876, 7331, 9974, 10105, 10199, 10300, 10337, 10398, 10474, 10490, 10646, 10660, 10697, 10868, 11074, 11117, 11197, 11394, 11609, 11770, 11790, 11793, 11816, 11942, 11944, 12176, 12181, 12201, 12297, 12298, 12334, 12404, 12597, 12657, 12751, 12783, 12839, 1993, 2839, 3205, 3478, 4049, 4161, 4240, 4291, 4671, 4750, 4801, 5581, 5953, 6625, 6889, 7364, 10052, 10347, 10475, 10773, 10852, 11019, 11263, 12866]

RouteIDsGoogleDirection0StepOk = [1512, 1543, 1624, 1625, 1797, 1993, 2223, 2304, 2341, 2553, 2627, 2669, 2676, 2715, 2784, 2832, 2837, 2839, 2897, 3070, 3074, 3145, 3171, 3205, 3336, 3432, 3538, 3578, 3764, 3782, 3958, 3961, 3974, 4049, 4059, 4068, 4077, 4161, 4224, 4240, 4291, 4301, 4625, 4671, 4742, 4750, 4755, 4762, 4768, 4788, 4811, 4920, 5002, 5102, 5138, 5261, 5285, 5307, 5391, 5439, 5581, 5647, 5698, 5741, 5763, 5860, 5862, 5953, 6119, 6220, 6270, 6415, 6455, 6588, 6625, 6695, 6871, 6876, 6889, 7018, 7182, 7331, 7364, 9990, 10052, 10065, 10300, 10337, 10398, 10475, 10556, 10646, 10660, 10773, 10789, 10852, 10868, 11019, 11070, 11074, 11197, 11247, 11394, 11409, 11453, 11476, 11574, 11592, 11604, 11790, 11793, 11816, 11844, 11868, 11894, 11944, 11963, 12176, 12181, 12298, 12334, 12597, 12657, 12733, 12783, 12839, 12866]
RouteIDsGoogleDirection1StepOk = [1961, 1994, 2248, 2292, 2299, 2329, 2478, 2653, 3346, 4214, 4460, 4517, 4606, 4688, 4801, 4816, 4830, 4944, 5086, 5384, 5564, 5590, 6165, 6272, 6308, 6479, 6486, 7363, 9974, 10105, 10199, 10347, 10426, 10474, 10490, 10697, 11046, 11117, 11263, 11525, 11587, 11609, 11727, 11770, 12297, 12317, 12741]
RouteIDsGoogleDirection2StepsOk = [2350, 4117, 6996, 12201]
RouteIDsGoogleDirection3StepsOk = [1784, 3478, 5144, 5945, 10653]
RouteIDsGoogleDirection4StepsOk = []
RouteIDsGoogleDirection5StepsOk = [3450]


def getRouteIdExistAndStepNum(routeObj):
    output = False, -1

    if routeObj.instructions_id in RouteIDsStreetViewOk:
        if routeObj.instructions_id in RouteIDsGoogleDirection0StepOk:
            output = True, 0

        elif routeObj.instructions_id in RouteIDsGoogleDirection1StepOk:
            output = True, 1

        elif routeObj.instructions_id in RouteIDsGoogleDirection2StepsOk:
            output = True, 2

        elif routeObj.instructions_id in RouteIDsGoogleDirection3StepsOk:
            output = True, 3

        elif routeObj.instructions_id in RouteIDsGoogleDirection4StepsOk:
            output = True, 4

        elif routeObj.instructions_id in RouteIDsGoogleDirection5StepsOk:
            output = True, 5

        else:
            output = False, -1

    return output

def getTrueRoutes(routesObj):
    output = []

    for routeObj in routesObj.routes:
        if routeObj.instructions_id in RouteIDsStreetViewOk:
            if routeObj.instructions_id in RouteIDsGoogleDirection0StepOk:
                output.append(routeObj)

            elif routeObj.instructions_id in RouteIDsGoogleDirection1StepOk:
                output.append(routeObj)

            elif routeObj.instructions_id in RouteIDsGoogleDirection2StepsOk:
                output.append(routeObj)

            elif routeObj.instructions_id in RouteIDsGoogleDirection3StepsOk:
                output.append(routeObj)

            elif routeObj.instructions_id in RouteIDsGoogleDirection4StepsOk:
                output.append(routeObj)

            elif routeObj.instructions_id in RouteIDsGoogleDirection5StepsOk:
                output.append(routeObj)

    return output
