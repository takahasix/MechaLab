# Minimal local controller. Replace this with your own learned policy.
def policy(observation):
    return {"bearing_rad": observation["flag"]["bearing_rad"]}
