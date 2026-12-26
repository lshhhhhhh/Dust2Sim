"""Private notes for the ten players of ONE map. Never put them in a replay."""
import json
import sys

KEY = "match_memory"
MAX_BYTES = 64 * 1024
# An observation is always an object. This control line never reaches decide().
FINISH = "null\n"


def pack(memory):
    """Only round-trip explicit opt-ins. Old bots still start with an empty dict."""
    if KEY not in memory:
        return "null"
    notes = memory[KEY]
    if not isinstance(notes, dict):
        raise ValueError("match_memory must be a JSON object")
    try:
        data = json.dumps(notes, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        size = len(data.encode("utf-8"))
        if size > MAX_BYTES:
            raise ValueError
        # Reject lossy conversions such as integer keys becoming string keys.
        if json.loads(data) != notes:
            raise ValueError
    except (ValueError, TypeError, OverflowError, RecursionError) as exc:
        raise ValueError("match_memory requires a lossless JSON object with string keys, "
                         "at most 65536 UTF-8 bytes") from exc
    return data


def unpack(data):
    return {} if data == "null" else {KEY: json.loads(data)}


def serve(decide):
    """Identical protocol for isolated ladder seats and local strict workers."""
    memory = unpack(sys.stdin.readline().rstrip("\n"))
    for line in sys.stdin:
        if line == FINISH:
            print(pack(memory), flush=True)
            return
        print(json.dumps(decide(json.loads(line), memory), separators=(",", ":")), flush=True)


class MapMemory:
    """Slots are indexed by (original team, team member), independent of T/CT."""
    def __init__(self):
        self._slots = ["null"] * 10
        self._previous = None

    def start(self, info):
        if info is None or info["attack_team"] not in (0, 1):
            raise ValueError("Pro requires round metadata and an attacking team")
        expected = self._previous["round"] + 1 if self._previous else 1
        if info["round"] != expected:
            raise ValueError(f"Expected round {expected}. Use a fresh MapMemory for each map")
        return dict(info, mode="pro", previous=self._previous and self._previous.copy())

    def load(self, info):
        return self._in_seat_order(self._slots, info["attack_team"])

    @staticmethod
    def _in_seat_order(slots, attack):
        # Swapping two groups of five is its own inverse.
        return slots[5:] + slots[:5] if attack else slots.copy()

    def commit(self, info, snapshots, result, plant_turn):
        if len(snapshots) != 10:
            raise ValueError("Expected ten private snapshots")
        attack = info["attack_team"]
        self._previous = dict(round=info["round"], winner=result["score"].index(1) ^ attack,
                              reason=result["reason"], plant_turn=plant_turn)
        self._slots = self._in_seat_order(snapshots, attack)


class WorkerNotes:
    """A private prelude and a single flush, outside the per-tick protocol."""
    def __init__(self, snapshots):
        self.snapshots = snapshots

    def send(self, bots):
        for bot, data in zip(bots, self.snapshots, strict=True):
            bot.send(data + "\n")

    def receive(self, bots, game):
        starts = [bot.send(FINISH) for bot in bots]
        for i, (bot, start) in enumerate(zip(bots, starts)):
            # The action line limit is unchanged. Allow one newline after the notes.
            line = bot.receive(start, game.turn + 1, max_line=MAX_BYTES + 1)
            if line is None:
                continue  # the strict referee reports the worker failure
            try:
                if not line.endswith("\n") or len(line[:-1].encode("utf-8")) > MAX_BYTES:
                    raise ValueError
                self.snapshots[i] = pack(unpack(line[:-1]))
            except (ValueError, RecursionError):
                bot.strike(game.turn + 1, "Invalid match_memory from seat " + str(i))
        self.plant_turn = planted_at(game)


def planted_at(game):
    from game import FUSE_TICKS
    return None if game.fuse is None else game.fuse - FUSE_TICKS
