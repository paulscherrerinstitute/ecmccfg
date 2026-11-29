"""Kinematic play operator; no secondary inertial body or impacts."""


def play(drive_position, previous_load, width):
    half = width / 2
    return min(max(previous_load, drive_position-half), drive_position+half)


def engagement(drive_position, load_position, width):
    gap = drive_position-load_position
    if width == 0:
        return "rigid"
    if gap >= width/2:
        return "positive"
    if gap <= -width/2:
        return "negative"
    return "free"
