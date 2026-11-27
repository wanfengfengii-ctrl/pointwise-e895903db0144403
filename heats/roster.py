from dataclasses import dataclass

from local_http import BusinessError, identifier


@dataclass(frozen=True)
class Roster:
    runners: tuple[str, ...]

    def contains(self, runner):
        return runner in self.runners


def freeze_roster(runners):
    if not isinstance(runners, list) or not runners:
        raise BusinessError(400, 'invalid_roster')
    ordered = tuple(identifier(runner, 'runner') for runner in runners)
    if len(set(ordered)) != len(ordered):
        raise BusinessError(400, 'duplicate_runner')
    return Roster(ordered)
