"""Ten independent seats on the league referee. Radio is public within a side."""
import json

import lateral
import weapon_loot
from team_buy import BUY_TICKS, teammate_stock
from league import LeagueGame, throw_status
from loadout import WEAPONS
from cs2_map import XY
from utility_lineups import add_lineups


DEFAULT_CAPTAINS = (0, 5)
RADIO_COOLDOWN_TICKS = 5
# Preserve the v1 protocol fields, without a synthetic accuracy modifier.
RADIO_PENALTY_TICKS = 0
RADIO_CALLS = {
    "ATTACK A": "进攻 A", "ATTACK B": "进攻 B",
    "DEFEND A": "防守 A", "DEFEND B": "防守 B",
    "FLASH <id>": "指定席号交闪", "SMOKE <id>": "指定席号放烟",
    "READY": "已就绪", "DONE": "任务已完成", "CANCEL": "取消当前任务",
}


cdef object _copy_observation(object value):
    """Isolate the referee's JSON-shaped fields without a text round trip."""
    cdef dict result
    cdef object key, item
    if type(value) is dict:
        result = {}
        for key, item in (<dict>value).items():
            if type(key) is not str:
                return json.loads(json.dumps(value))
            result[key] = _copy_observation(item)
        return result
    if type(value) is list or type(value) is tuple:
        return [_copy_observation(item) for item in value]
    if value is None or type(value) is str or type(value) is int or type(value) is float or type(value) is bool:
        return value
    return json.loads(json.dumps(value))


class SeatGame(LeagueGame):
    def __init__(self, n, seed, accounts=None, captains=DEFAULT_CAPTAINS, match_info=None):
        if n != 10:
            raise ValueError("Ten seats required")
        if len(captains) != 2 or any(type(seat) is not int or seat not in range(5*side, 5*side+5)
                                     for side,seat in enumerate(captains)):
            raise ValueError("Expected one captain per side: an attacker 0–4 and a defender 5–9")
        self.captains = tuple(captains)
        self.match_info = match_info
        self._board_json = None
        super().__init__(2, seed, accounts)
        self.inboxes = [[] for _ in self.units]
        self.transmissions = []
        for u in self.units:
            u.update(distracted_until=0, radio_ready=0)

    def header(self):
        board = dict(super().header(), interface="seat-v1", radio_ticks=RADIO_COOLDOWN_TICKS,
                     radio_penalty_ticks=RADIO_PENALTY_TICKS, radio_calls=RADIO_CALLS.copy(),
                     radio_after_death=True, killfeed=True, teammate_yaw=True, teammate_hp=True)
        if self.match_info is not None:
            board["match"] = dict(self.match_info,score=list(self.match_info["score"]))
        return board

    def observe(self, seat):
        me = self.units[seat]
        captain = self.captains[me["side"]]
        feet = self.coordinate(me)
        own = dict(me, node=me["pos"], pos=list(feet[:2]), cues=[], smoke_cues=self.smoke_cues(me),
                   flash_fade_until=me["blind_until"],  # compatibility alias for older scripts
                   has_c4=self.winner is None and seat==self.c4_carrier,zones=self.visible_zones(me),
                   role="captain" if seat == captain else "member")
        own.update(move_blocked=seat in self.blocked,use_site=self.site_for_unit(me),lateral=lateral.status(self.rails[seat],self.relative_moves.get(seat)))
        own.update(throw_status(me))
        if self.airborne_thrower(me):
            own["lineups"] = []
        else:
            add_lineups(own, me["pos"], feet)
        own.update(self.damage_feedback(me))
        teammates = [dict(id=ally["id"], node=ally["pos"], pos=list(self.coordinate(ally)[:2]),
                          yaw=ally["yaw"], hp=ally["hp"])
                     for ally in self.units
                     if ally is not me and ally["side"] == me["side"] and ally["hp"]]
        if self.turn < BUY_TICKS:
            for ally in teammates:
                ally.update(teammate_stock(self.units[ally["id"]]))
        contacts = []
        if me["hp"]:
            for other in self.units:
                node = other["pos"]
                if other is not me and other["hp"] and self.sees_player(me,other):
                    contact = dict(id=other["id"],side=other["side"],node=node,pos=list(self.coordinate(other)[:2]),
                                   has_c4=self.winner is None and other["id"]==self.c4_carrier)
                    if other["side"] != me["side"]:
                        line = self.shot_line(me,other)
                        depth = next((i for i,body in enumerate(line) if body is other),None)
                        # A visible shoulder may lie outside the centre-line proxy.
                        # Never turn a missing proxy intersection into a forced miss.
                        within = (depth if depth is not None else len(line)) < WEAPONS[me["gun"]].max_bodies
                        contact.update(exposure=25*len(self.player_points(me,other)),speed=round(other["speed"],2),
                                       hit_pct=round(100*self.hit_chance(me,other)) if within else 0)
                        if line and line[0] is not other:
                            contact.update(blocked_by=line[0]["id"],bodies_before=depth)
                    contacts.append(contact)
            for f in self.flashes:
                node = f["path"][self.turn-f["start"]]
                if self.flash_visible(me,f):
                    own["cues"].append(dict(id=f["id"],node=node))
        visible_ids = {c["id"] for c in contacts}
        footsteps = self.heard_steps(me,visible_ids)
        defuse_sounds = self.heard_defuses(me)
        for sound in defuse_sounds:
            if sound["id"] not in visible_ids and sound["hit_pct"] > 0:
                contacts.append(dict(sound,source="defuse_sound",has_c4=False,
                                     exposure=0,speed=0.))
        obs = dict(turn=self.turn, phase="buy" if self.turn < BUY_TICKS else "live", footsteps=footsteps,
                    gunshots=self.heard_gunshots(me),
                    me=own, captain_id=captain, teammates=teammates, contacts=contacts, radio=self.inboxes[seat],
                    killfeed=[event.copy() for event in self.killfeed],
                    dropped_c4=self.dropped_c4 if self.knows_dropped_c4(me) else None,
                    site=self.site if self.winner is None else None, fuse=self.fuse if self.winner is None else None,
                    post_round=self.post_round(), ground_weapons=weapon_loot.seen(self,me),
                    defuse_sounds=defuse_sounds, loss_streak=self.losses[me["side"]])
        obs["shop_trades"] = [e.copy() for e in self.shop_trades if e["sender"] == seat or
                              (e["target"] == seat and e["sender"] // 5 == seat // 5)]
        if self.match_info is not None:
            obs["match"] = dict(self.match_info,score=list(self.match_info["score"]),
                                team=me["side"] ^ self.match_info["attack_team"])
        return obs

    def local_observation(self, seat):
        """Private observation for the trusted, in-process runner."""
        if self.turn == 0:
            return json.loads(self.encode(seat))
        return _copy_observation(self.observe(seat))

    def encode(self, seat):
        packet = json.dumps(self.observe(seat), ensure_ascii=False, separators=(",",":"))
        if self.turn == 0:
            # Only the public header is shared. Cache its immutable JSON for
            # this round, never a seat's observation or a previous score.
            if self._board_json is None:
                self._board_json = json.dumps(self.header(), ensure_ascii=False, separators=(",",":"))
            return packet[:-1] + ',"board":' + self._board_json + '}\n'
        return packet + "\n"

    def decode(self, seat, line):
        value = json.loads(line)
        if not isinstance(value,dict) or value.keys()-{"action","say"}:
            raise ValueError("Expected {action, say?} for the current seat only")
        action = value.get("action",["wait"])
        if not isinstance(action,list) or not action or not isinstance(action[0],str):
            raise ValueError("Invalid action")
        if not self.valid_action(action[0],action[1:]):
            raise ValueError("Unknown action or invalid arguments")
        say = value.get("say","")
        if not isinstance(say,str) or any(not c.isprintable() for c in say):
            raise ValueError("Radio accepts one line of text")
        return dict(action=action,say=say.strip())

    def step(self, orders):
        if self.done:
            raise ValueError("Round already settled")
        sides = {0:{},1:{}}
        self.transmissions = []
        for seat,u in enumerate(self.units):
            response = orders.get(seat,{})
            # A player stays on team comms until round end. The avatar alone
            # loses its actions. Dying does not reset an existing cooldown.
            if u["hp"]:
                sides[u["side"]][seat] = response.get("action",["wait"])
            say = response.get("say","")
            if say and u["radio_ready"] <= self.turn:
                self.transmissions.append(dict(sender=seat,sent=self.turn,text=say))
                u["radio_ready"] = self.turn + RADIO_COOLDOWN_TICKS
        super().step(sides)
        self.inboxes = [[] for _ in self.units]
        for msg in self.transmissions:
            for u in self.units:
                if u["side"] == msg["sender"]//5 and u["id"] != msg["sender"]:
                    self.inboxes[u["id"]].append(msg)
        return self.frame()

    def frame(self):
        return dict(super().frame(),radio=list(self.transmissions),
                    killfeed=[event.copy() for event in self.killfeed],
                    distracted=[u["distracted_until"] for u in self.units])


# Per-shot hit probability fitted on CS2 professional shots (pro_aim.pyx).
from pro_aim import with_pro_aim  # noqa: E402
SeatGame = with_pro_aim(SeatGame)
