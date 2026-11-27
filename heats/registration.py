from dataclasses import dataclass

from heats.roster import Roster, freeze_roster
from heats.state import HeatRecord
from local_http import BusinessError, identifier


@dataclass(frozen=True)
class HeatRegistration:
    heat_id: str
    roster: Roster


def prepare_registration(heat_id, runners):
    return HeatRegistration(identifier(heat_id, 'heat_id'), freeze_roster(runners))


def match_registration(record: HeatRecord, registration: HeatRegistration):
    if record.heat_id != registration.heat_id or record.roster != registration.roster:
        raise BusinessError(409, 'heat_conflict')
