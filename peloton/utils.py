
from enum import Enum
from typing import Any

class RideType(Enum):
    POWER_ZONE = 1
    SPRINT = 2
    UNKNOWN = 3
    
def classify_ride(ride_details: dict[str, Any]) -> tuple[str, RideType]:
    ride_type = RideType.UNKNOWN

    is_pz = ride_details.get('is_power_zone_class', False)
    ride_title = ride_details.get('title', '')

    title = ride_title.lower()

    if is_pz or 'power' in title:
        ride_type = RideType.POWER_ZONE
    elif 'sprint' in title:
        ride_type = RideType.SPRINT
    
    return ride_title, ride_type

def require(d: dict, key: str):
      if (v := d.get(key)) is None:          
          raise ValueError(f"missing required field: {key}")
      return v