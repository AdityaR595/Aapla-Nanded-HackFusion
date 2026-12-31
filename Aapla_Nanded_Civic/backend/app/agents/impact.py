"""Conservative citizen-reported impact; only a review signal, not a verified fact."""
RANK={"Low":0,"Medium":1,"High":2,"Critical":3}
def impact_priority(priority,severity="unknown",people=None):
    levels={**RANK}
    target=priority
    if severity=="hazard":target="Critical"
    elif severity=="disruption" or (people or 0)>=50:target="High"
    if levels.get(target,0)<levels.get(priority,0):target=priority
    return target
