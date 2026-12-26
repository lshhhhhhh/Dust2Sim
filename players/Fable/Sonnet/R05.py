
import math

# ---- node constants (Inferno 2000952) ----
SITE_A, SITE_B = 1406, 4547

def _enemies(obs):
    me = obs["me"]["side"]
    return [c for c in obs.get("contacts", []) if c.get("side") is not None and c.get("side") != me and c.get("source") != "defuse_sound"]


def _tk_block(obs, c):
    b = c.get("blocked_by")
    if b is None: return False
    me = obs["me"]
    if b == me["id"]: return False
    side = me["side"]
    return (0 <= b <= 4) if side == 0 else (5 <= b <= 9)

def _sounds(obs):
    me = obs["me"]["side"]
    return [c for c in obs.get("contacts", []) if c.get("side") is not None and c.get("side") != me and c.get("source") == "defuse_sound"]

def buy_plan(obs, memory):
    me = obs["me"]; cash = me["cash"]; side = me["side"]
    pr = obs["board"]["side_prices"]["T" if side == 0 else "CT"]
    rifle = pr["rifle"]; items = []
    m = obs.get("match", {})
    rnd = m.get("round", 1); hl = m.get("half_length", 12)
    kit = 400 if side == 1 else 0
    score = m.get("score") or [0, 0]
    try: opp = score[1]
    except Exception: opp = 0
    pistol_rd = rnd in (1, hl + 1) and m.get("starting_cash", 800) <= 800
    ot = rnd > 2 * hl
    last = rnd in (hl, 2 * hl)
    desperate = ot or last or opp >= m.get("target_score", 13) - 1
    prev = m.get("previous") or {}
    after_pistol_win = (rnd in (2, hl + 2)) and prev.get("winner") == m.get("team") and m.get("starting_cash", 800) <= 800
    if me.get("primary") and me.get("primary") != "pistol":
        # already have a primary (kept from last round)
        if cash >= 650 + 200 and me.get("armor", 0) < 100: items += ["helmet" if cash >= 1000 else "armor"]
        items += ["flash", "smoke", "flash"] if cash > 1200 else ["flash"]
        if side == 1 and not me.get("defuse_kit"): items.insert(0, "defuse_kit")
        return items
    if side == 1 and me["id"] == 9 and cash >= 4750 + 1000 + 400:
        return ["awp", "helmet", "defuse_kit", "flash"] + (["smoke"] if cash >= 6700 else [])
    if pistol_rd:
        if cash >= 650 and cash < 1500:
            items = ["armor"] + (["flash"] if cash >= 850 else [])
        return items
    need = rifle + 1000
    if cash >= need:
        items = ["rifle", "helmet"]
        if side == 1: items.append("defuse_kit")
        items += ["smoke", "flash", "flash", "he"]
        return items
    if desperate:
        if cash >= rifle + 650:
            items = ["rifle", "armor"]
            if side == 1 and cash >= rifle + 650 + 400: items.append("defuse_kit")
            items += ["flash", "smoke"]
        elif cash >= pr["smg"] + 650:
            items = ["smg", "armor", "flash"]
        elif cash >= 650:
            items = ["armor"] + (["flash"] if cash >= 850 else [])
        return items
    if after_pistol_win and cash >= pr["smg"] + 650:
        return ["smg", "armor"]
    memory["saving"] = True   # unified eco: buy nothing
    return []


import json as _json
SCRIPTS = _json.loads('{"A1": [[[0, ["move", 5309]], [60, ["move", 3047]], [69, ["smoke", 7389]], [75, ["strafe", 5691, 3473]], [82, ["strafe", 5918, 3473]], [91, ["hold", 6370]], [95, ["strafe", 6370, 6796]], [124, ["strafe", 3643, 6796]], [134, ["strafe", 1432, 6796]], [140, ["hold", 6796]], [178, ["strafe", 6796, 1509]], [197, ["move", 1442]], [198, ["strafe", 6796, 1509]], [204, ["move", 1410]], [205, ["strafe", 6796, 1509]], [239, ["move", 1411]], [240, ["strafe", 6796, 1509]], [246, ["move", 1435]], [247, ["strafe", 6796, 1509]]], [[0, ["hold", 3119]], [2, ["move", 5918]], [50, ["strafe", 5918, 3473]], [69, ["hold", 6370]], [90, ["strafe", 3473, 6370]], [111, ["move", 6366]], [114, ["hold", 4295]], [115, ["strafe", 3643, 4020]], [134, ["strafe", 1509, 4295]], [143, ["strafe", 1725, 7390]], [153, ["hold", 7390]], [178, ["hold", 3872]]], [[0, ["hold", 3119]], [4, ["move", 5309]], [67, ["move", 657]], [105, ["strafe", 775, 6210]], [115, ["strafe", 6210, 6242]], [120, ["strafe", 6242, 6370]], [126, ["strafe", 6370, 6796]], [132, ["strafe", 3643, 6796]], [133, ["strafe", 1406, 6796]], [162, ["use"]], [178, ["strafe", 1646, 7390]], [192, ["hold", 7390]], [193, ["hold", 1760]], [194, ["hold", 7379]], [195, ["hold", 7354]], [196, ["hold", 7353]], [197, ["hold", 1706]], [198, ["hold", 7390]], [199, ["hold", 1706]], [200, ["hold", 7390]], [201, ["hold", 1703]], [202, ["hold", 7390]]], [[0, ["hold", 3119]], [6, ["move", 5309]], [77, ["move", 6172]], [99, ["strafe", 6330, 3872]], [115, ["strafe", 6731, 4295]], [124, ["hold", 4295]], [125, ["strafe", 3872, 4295]], [133, ["strafe", 1509, 4295]], [140, ["hold", 4295]], [178, ["strafe", 4295, 3643]], [189, ["hold", 3643]]], [[0, ["hold", 3119]], [8, ["move", 5918]], [59, ["strafe", 5918, 3473]], [77, ["strafe", 8595, 3473]], [88, ["hold", 6370]], [100, ["strafe", 6370, 6796]], [116, ["move", 6674]], [124, ["fire", 4020]], [130, ["strafe", 3643, 6796]], [131, ["strafe", 1432, 6796]], [138, ["hold", 6796]], [178, ["strafe", 1432, 7521]], [184, ["hold", 7521]]]], "A2": [[[0, ["move", 5309]], [60, ["move", 3047]], [69, ["smoke", 7389]], [75, ["strafe", 5691, 3473]], [82, ["strafe", 5918, 3473]], [91, ["hold", 6370]], [95, ["strafe", 6370, 6796]], [124, ["strafe", 3643, 6796]], [134, ["strafe", 1432, 6796]], [140, ["hold", 6796]]], [[0, ["hold", 3119]], [2, ["move", 5918]], [50, ["strafe", 5918, 3473]], [69, ["hold", 6370]], [90, ["strafe", 3473, 6370]], [111, ["move", 6366]], [114, ["fire", 7484]], [120, ["strafe", 3643, 4020]], [137, ["strafe", 1509, 4295]], [147, ["strafe", 1725, 7390]], [156, ["hold", 7390]], [174, ["hold", 3872]]], [[0, ["hold", 3119]], [4, ["move", 5309]], [67, ["move", 657]], [105, ["strafe", 775, 6210]], [115, ["strafe", 6210, 6242]], [120, ["strafe", 6242, 6370]], [126, ["strafe", 6370, 6796]], [132, ["strafe", 3643, 6796]], [133, ["strafe", 1406, 6796]], [158, ["use"]], [174, ["strafe", 1646, 7390]], [187, ["hold", 7390]], [188, ["strafe", 1646, 7390]], [189, ["hold", 7390]], [193, ["hold", 1760]], [194, ["hold", 7379]], [195, ["hold", 7354]], [196, ["hold", 7353]], [197, ["hold", 1706]], [198, ["hold", 7390]], [199, ["hold", 1706]], [200, ["hold", 7390]], [201, ["hold", 1703]], [202, ["hold", 7390]]], [[0, ["hold", 3119]], [6, ["move", 5309]], [77, ["move", 6172]], [99, ["strafe", 6330, 3872]], [115, ["strafe", 6731, 4295]], [124, ["hold", 4295]], [125, ["strafe", 3872, 4295]]], [[0, ["hold", 3119]], [8, ["move", 5918]], [59, ["strafe", 5918, 3473]], [77, ["strafe", 8595, 3473]], [88, ["hold", 6370]], [100, ["strafe", 6370, 6796]], [116, ["move", 6674]], [124, ["fire", 4020]], [130, ["strafe", 3643, 6796]], [131, ["strafe", 1432, 6796]], [138, ["hold", 6796]]]], "A3": [[[0, ["move", 5309]], [60, ["move", 3047]], [69, ["smoke", 7389]], [75, ["strafe", 5691, 3473]], [82, ["strafe", 5918, 3473]], [91, ["strafe", 8595, 3473]], [101, ["strafe", 6370, 6374]], [106, ["hold", 3473]], [185, ["strafe", 6370, 6374]], [204, ["strafe", 3643, 4334]], [216, ["strafe", 1432, 7390]], [222, ["hold", 7390]], [260, ["strafe", 6796, 1509]], [274, ["move", 1417]], [275, ["strafe", 6796, 1509]], [281, ["move", 1436]], [282, ["strafe", 6796, 1509]], [285, ["move", 6838]], [286, ["strafe", 6796, 1509]], [292, ["move", 1419]], [293, ["strafe", 6796, 1509]], [299, ["move", 1442]], [300, ["strafe", 6796, 1509]], [306, ["move", 1410]], [307, ["strafe", 6796, 1509]], [313, ["move", 1432]], [314, ["strafe", 6796, 1509]], [320, ["move", 6862]], [321, ["strafe", 6796, 1509]], [327, ["move", 1429]], [328, ["strafe", 6796, 1509]], [334, ["move", 3859]]], [[0, ["knife"]], [1, ["move", 5559]], [40, ["switch"]], [41, ["strafe", 5559, 3473]], [54, ["hold", 3473]], [85, ["strafe", 5918, 3473]], [96, ["strafe", 3473, 6370]], [109, ["hold", 3473]], [185, ["strafe", 3473, 6370]], [189, ["strafe", 6370, 3643]], [198, ["strafe", 3643, 4334]], [208, ["strafe", 1725, 7521]], [232, ["hold", 7521]], [260, ["strafe", 1725, 3872]], [262, ["hold", 3872]], [263, ["strafe", 1725, 3872]], [264, ["hold", 3872]]], [[0, ["hold", 3119]], [4, ["move", 5309]], [67, ["move", 186]], [72, ["smoke", 3595]], [78, ["strafe", 5691, 3473]], [88, ["strafe", 5918, 3473]], [97, ["strafe", 6370, 3643]], [112, ["move", 3277]], [113, ["strafe", 6370, 3643]], [116, ["move", 8601]], [117, ["strafe", 6370, 3643]], [120, ["move", 3277]], [121, ["strafe", 6370, 3643]], [124, ["move", 8601]], [125, ["strafe", 6370, 3643]], [128, ["move", 3277]], [129, ["strafe", 6370, 3643]], [132, ["move", 8601]], [133, ["strafe", 6370, 3643]], [136, ["move", 3277]], [137, ["strafe", 6370, 3643]], [140, ["move", 8601]], [141, ["strafe", 6370, 3643]], [144, ["move", 3277]], [145, ["strafe", 6370, 3643]], [148, ["move", 8601]], [149, ["strafe", 6370, 3643]], [152, ["move", 3277]], [153, ["strafe", 6370, 3643]], [156, ["move", 8601]], [157, ["strafe", 6370, 3643]], [160, ["move", 3277]], [161, ["strafe", 6370, 3643]], [164, ["move", 8601]], [165, ["strafe", 6370, 3643]], [168, ["move", 3277]], [169, ["strafe", 6370, 3643]], [172, ["move", 8601]], [173, ["strafe", 6370, 3643]], [176, ["move", 3277]], [177, ["strafe", 6370, 3643]], [180, ["move", 8601]], [181, ["strafe", 6370, 3643]], [184, ["move", 3277]], [185, ["strafe", 6370, 3643]], [203, ["move", 1406]], [206, ["strafe", 6370, 3643]], [207, ["fire", 7484]], [213, ["strafe", 1406, 6796]], [244, ["use"]], [260, ["strafe", 1646, 7390]], [273, ["hold", 7390]], [276, ["strafe", 1646, 7390]], [277, ["hold", 7390]]], [[0, ["hold", 3119]], [6, ["move", 5309]], [77, ["move", 6172]], [99, ["strafe", 6330, 3872]], [115, ["strafe", 6731, 3872]], [124, ["hold", 3872]], [189, ["strafe", 3872, 4334]], [197, ["strafe", 1509, 4334]], [204, ["strafe", 4020, 3643]], [223, ["hold", 3643]], [260, ["strafe", 4295, 3643]], [274, ["hold", 3643]], [275, ["strafe", 4295, 3643]], [276, ["hold", 3643]]], [[0, ["hold", 3119]], [8, ["move", 5918]], [59, ["strafe", 5918, 3473]], [64, ["smoke", 3473, "exact"]], [70, ["strafe", 5918, 3473]], [84, ["move", 8599]], [89, ["fire", 6402]], [95, ["strafe", 8595, 3473]], [97, ["strafe", 6370, 6374]], [102, ["hold", 3473]], [185, ["strafe", 6370, 6374]], [196, ["strafe", 3643, 4334]], [206, ["strafe", 1432, 1725]], [212, ["hold", 1725]], [260, ["strafe", 1432, 7521]], [266, ["hold", 7521]]]], "A4": [[[0, ["move", 5309]], [60, ["move", 6172]], [82, ["strafe", 6330, 3872]], [98, ["strafe", 6731, 4295]], [107, ["hold", 4295]], [115, ["hold", 3872]], [191, ["strafe", 3872, 4295]], [199, ["strafe", 1509, 4295]], [207, ["strafe", 1725, 7390]], [223, ["hold", 7390]], [238, ["strafe", 1725, 3872]], [240, ["hold", 3872]]], [[0, ["hold", 3119]], [2, ["move", 5309]], [63, ["move", 186]], [68, ["smoke", 3595]], [74, ["move", 6172]], [92, ["strafe", 6330, 3872]], [108, ["strafe", 6731, 6796]], [117, ["hold", 3872]], [191, ["strafe", 3872, 6796]], [211, ["strafe", 1509, 6796]], [219, ["strafe", 4020, 3643]]], [[0, ["hold", 3119]], [4, ["move", 3159]], [34, ["smoke", 8597]], [40, ["move", 5918]], [62, ["strafe", 5918, 3473]], [82, ["strafe", 8595, 3473]], [86, ["hold", 8597]], [176, ["strafe", 8595, 3473]], [180, ["strafe", 6370, 6796]], [196, ["move", 1406]], [197, ["strafe", 6370, 6796]], [198, ["move", 1406]], [199, ["strafe", 1406, 6796]], [222, ["use"]], [238, ["strafe", 1646, 7390]], [251, ["hold", 7390]], [252, ["strafe", 1646, 7390]], [253, ["hold", 7390]]], [[0, ["hold", 3119]], [6, ["hold", 5550]], [25, ["move", 5918]], [73, ["strafe", 5918, 3473]], [91, ["hold", 3473]], [100, ["strafe", 3473, 6370]], [104, ["hold", 8597]], [176, ["strafe", 3473, 6370]], [195, ["move", 6366]], [198, ["fire", 7484]], [204, ["strafe", 3643, 4020]], [219, ["strafe", 1725, 6796]]], [[0, ["hold", 3119]], [8, ["hold", 5550]], [30, ["move", 5918]], [81, ["strafe", 5918, 3473]], [99, ["strafe", 8595, 3473]], [107, ["hold", 8597]], [176, ["strafe", 8595, 3473]], [185, ["strafe", 6370, 3643]], [201, ["move", 6673]], [209, ["he", 1549]], [215, ["strafe", 3643, 4295]], [218, ["strafe", 1646, 6796]], [230, ["strafe", 1509, 1406]]]], "B1": [[[0, ["move", 908]], [38, ["strafe", 908, 6906]], [60, ["strafe", 3479, 6906]], [65, ["strafe", 3771, 6906]], [68, ["hold", 3667]], [77, ["hold", 6906]], [179, ["strafe", 3771, 6906]], [183, ["strafe", 3771, 3841]], [198, ["strafe", 6906, 3841]], [202, ["strafe", 6970, 3841]], [203, ["strafe", 6970, 1670]], [208, ["strafe", 1670, 4962]], [216, ["strafe", 7610, 7949]], [237, ["strafe", 1670, 4547]], [248, ["hold", 4547]], [260, ["strafe", 1895, 4962]], [274, ["hold", 4962]]], [[0, ["hold", 3119]], [2, ["move", 908]], [41, ["strafe", 908, 6970]], [62, ["strafe", 3479, 6906]], [70, ["strafe", 3771, 6970]], [75, ["hold", 3667]], [77, ["hold", 6906]], [179, ["strafe", 3771, 6970]], [188, ["strafe", 6970, 1670]], [201, ["strafe", 1670, 2210]], [210, ["strafe", 2165, 4962]], [221, ["strafe", 1670, 4547]], [236, ["hold", 4547]], [260, ["strafe", 7187, 7885]], [264, ["hold", 7885]], [301, ["hold", 7887]], [302, ["hold", 7886]], [307, ["hold", 7885]], [362, ["hold", 7887]], [363, ["hold", 7885]], [370, ["move", 7776]]], [[0, ["hold", 3119]], [4, ["move", 3479]], [48, ["strafe", 3479, 6906]], [70, ["strafe", 3771, 6970]], [73, ["hold", 3667]], [77, ["hold", 6906]], [179, ["strafe", 3771, 6970]], [202, ["strafe", 6970, 1670]], [211, ["strafe", 1670, 2210]], [216, ["move", 4547]], [244, ["use"]], [260, ["strafe", 7956, 7885]], [266, ["hold", 7885]]], [[0, ["hold", 3119]], [6, ["move", 3621]], [66, ["strafe", 3621, 6970]], [77, ["hold", 6906]], [179, ["strafe", 3621, 6970]], [185, ["strafe", 3771, 3841]], [190, ["strafe", 6970, 3841]], [201, ["strafe", 6970, 7610]], [204, ["move", 7710]], [209, ["strafe", 7710, 7949]], [225, ["strafe", 1670, 4547]], [243, ["hold", 4547]], [260, ["strafe", 7191, 6970]], [267, ["hold", 6970]]], [[0, ["hold", 3119]], [8, ["move", 3479]], [59, ["strafe", 3479, 6906]], [77, ["hold", 6906]], [179, ["strafe", 3479, 6906]], [183, ["strafe", 3771, 6970]], [208, ["strafe", 6970, 1670]], [215, ["strafe", 1670, 4962]], [222, ["move", 7949]], [241, ["strafe", 7949, 2210]], [244, ["strafe", 1670, 4547]], [255, ["move", 7560]], [256, ["strafe", 1670, 4547]], [260, ["strafe", 8202, 4547]], [287, ["hold", 4547]]]], "B2": [[[0, ["move", 908]], [38, ["strafe", 908, 6906]], [47, ["walk", 908, 6906]], [70, ["walk", 3479, 6906]], [79, ["walk", 3771, 6906]]], [[0, ["hold", 3119]], [2, ["move", 908]], [41, ["strafe", 908, 6970]], [49, ["walk", 908, 6970]], [73, ["walk", 3479, 6906]], [81, ["walk", 3771, 6970]], [95, ["strafe", 3771, 3841]], [106, ["strafe", 6970, 3841]], [112, ["strafe", 6970, 1670]], [115, ["strafe", 1670, 2210]], [122, ["strafe", 2165, 4962]], [131, ["strafe", 1670, 4547]], [143, ["hold", 4547]], [155, ["strafe", 7187, 7885]], [159, ["hold", 7885]], [198, ["hold", 7887]], [199, ["hold", 7886]], [201, ["hold", 7885]], [257, ["hold", 7887]], [258, ["hold", 7885]], [261, ["move", 7885]]], [[0, ["hold", 3119]], [4, ["move", 3479]], [48, ["strafe", 3479, 6906]], [54, ["walk", 3479, 6906]], [84, ["walk", 3771, 6970]], [101, ["strafe", 3771, 3841]], [108, ["strafe", 6970, 3841]], [114, ["strafe", 6970, 1670]], [117, ["strafe", 1670, 2210]], [122, ["move", 4547]], [139, ["use"]], [155, ["strafe", 7956, 7885]], [163, ["hold", 7885]]], [[0, ["hold", 3119]], [6, ["move", 3621]], [60, ["walk", 3621, 6906]], [70, ["walk", 3621, 6970]], [102, ["hold", 3667]], [155, ["move", 1895]], [159, ["strafe", 1895, 4962]]], [[0, ["hold", 3119]], [8, ["move", 3479]], [59, ["strafe", 3479, 6906]], [64, ["walk", 3479, 6906]], [95, ["walk", 3771, 6970]], [102, ["hold", 3667]], [155, ["move", 7191]], [158, ["strafe", 7191, 6970]], [181, ["hold", 6970]]]], "B3": [[[0, ["move", 3479]], [42, ["strafe", 3479, 6906]], [59, ["hold", 6906]], [179, ["strafe", 3479, 6906]], [184, ["strafe", 3771, 6970]], [186, ["strafe", 6715, 3841]], [193, ["hold", 3841]], [196, ["look", 87]], [199, ["strafe", 3771, 3841]], [200, ["strafe", 6906, 3841]], [206, ["strafe", 6970, 3841]], [208, ["strafe", 6970, 1670]], [214, ["strafe", 1670, 4962]], [223, ["strafe", 7610, 7949]], [232, ["strafe", 1670, 4547]], [260, ["move", 7610]], [276, ["strafe", 1670, 4547]], [285, ["hold", 4547]], [300, ["strafe", 7187, 7885]], [303, ["strafe", 7187, 7840]], [304, ["hold", 7838]], [305, ["hold", 7836]], [306, ["hold", 7773]], [307, ["hold", 7770]], [309, ["hold", 7885]], [310, ["hold", 7887]], [311, ["hold", 7886]], [312, ["hold", 7885]], [313, ["hold", 7776]], [314, ["hold", 7774]], [315, ["hold", 7771]], [319, ["hold", 7885]], [412, ["hold", 7887]], [413, ["hold", 7885]], [414, ["move", 7817]]], [[0, ["hold", 3119]], [2, ["move", 3479]], [42, ["hold", 6906]], [161, ["move", 3479]], [163, ["strafe", 3479, 6906]], [176, ["strafe", 908, 6906]], [184, ["hold", 6906]], [185, ["flash", 3733]], [191, ["look", 0]], [192, ["strafe", 3479, 6906]], [193, ["look", 75]], [194, ["strafe", 3479, 6906]], [195, ["look", 95]], [196, ["look", 104]], [197, ["look", 105]], [199, ["strafe", 3479, 6906]], [203, ["strafe", 3771, 6970]], [216, ["strafe", 6970, 1670]], [225, ["strafe", 1670, 2210]], [232, ["strafe", 2165, 2210]], [241, ["strafe", 1670, 4547]], [260, ["move", 7610]], [276, ["strafe", 1670, 4547]], [300, ["strafe", 1895, 4962]], [302, ["strafe", 1895, 7842]], [303, ["strafe", 1895, 7840]], [304, ["strafe", 1895, 7838]], [305, ["strafe", 1895, 7836]], [306, ["strafe", 1895, 7773]], [309, ["strafe", 1895, 4962]], [312, ["hold", 4962]], [313, ["strafe", 1895, 4962]], [314, ["hold", 4962]]], [[0, ["hold", 3119]], [4, ["move", 3479]], [46, ["hold", 6906]], [161, ["move", 3479]], [163, ["strafe", 3479, 6906]], [190, ["smoke", 7838]], [196, ["look", 134]], [197, ["look", 123]], [199, ["strafe", 6906, 6970]], [214, ["strafe", 6970, 1670]], [221, ["move", 4547]], [284, ["use"]], [300, ["strafe", 7956, 7885]], [306, ["hold", 7885]]], [[0, ["hold", 3119]], [6, ["move", 3621]], [52, ["hold", 6906]], [161, ["move", 3621]], [184, ["strafe", 3621, 6970]], [192, ["look", 159]], [193, ["look", 117]], [194, ["strafe", 3621, 6970]], [195, ["look", 113]], [199, ["strafe", 3621, 6970]], [207, ["strafe", 3621, 3841]], [208, ["smoke", 2438]], [214, ["strafe", 3771, 3841]], [218, ["strafe", 6970, 3841]], [224, ["strafe", 6970, 7610]], [229, ["strafe", 7610, 7949]], [245, ["strafe", 1670, 4547]], [260, ["move", 7610]], [276, ["strafe", 1670, 4547]], [296, ["move", 1670]], [297, ["strafe", 1670, 4547]], [300, ["move", 4178]], [301, ["strafe", 7191, 6970]], [304, ["strafe", 7191, 7838]], [305, ["strafe", 7191, 7836]], [306, ["strafe", 7191, 7773]], [307, ["strafe", 7191, 7770]], [309, ["strafe", 7191, 6970]], [314, ["hold", 6970]]], [[0, ["hold", 3119]], [8, ["move", 3479]], [60, ["move", 5808]], [61, ["move", 3479]], [68, ["move", 3140]], [69, ["move", 3479]], [72, ["move", 5825]], [73, ["move", 3479]], [76, ["move", 539]], [77, ["move", 3479]], [80, ["move", 5755]], [81, ["move", 3479]], [88, ["move", 571]], [89, ["move", 3479]], [92, ["move", 5756]], [93, ["move", 3479]], [100, ["move", 3096]], [101, ["move", 3479]], [108, ["move", 532]], [109, ["move", 3479]], [112, ["move", 3140]], [113, ["move", 3479]], [116, ["move", 5825]], [117, ["move", 3479]], [120, ["move", 539]], [121, ["move", 3479]], [124, ["move", 5755]], [125, ["move", 3479]], [132, ["move", 571]], [133, ["move", 3479]], [136, ["move", 5756]], [137, ["move", 3479]], [144, ["move", 3096]], [145, ["move", 3479]], [152, ["move", 532]], [153, ["move", 3479]], [156, ["move", 3140]], [157, ["move", 3479]], [160, ["move", 5825]], [161, ["move", 3479]], [177, ["strafe", 3479, 6970]], [192, ["look", 125]], [193, ["look", 111]], [194, ["strafe", 3479, 6970]], [195, ["look", 111]], [196, ["look", 112]], [199, ["strafe", 3479, 6970]], [205, ["move", 6666]], [209, ["fire", 2428]], [215, ["strafe", 3771, 6970]], [224, ["strafe", 6970, 1670]], [233, ["strafe", 1670, 7949]], [240, ["move", 7949]], [245, ["strafe", 7949, 2210]], [258, ["strafe", 1670, 4547]], [287, ["hold", 4547]], [300, ["strafe", 8202, 4547]], [303, ["strafe", 8202, 7840]], [304, ["strafe", 8202, 7838]], [305, ["strafe", 8202, 7836]], [306, ["hold", 7773]], [307, ["hold", 7770]], [309, ["strafe", 8202, 7843]], [310, ["strafe", 8202, 7887]], [311, ["strafe", 8202, 7886]], [312, ["strafe", 8202, 7885]], [313, ["strafe", 8202, 7776]], [314, ["strafe", 8202, 7774]]]], "B4": [[[0, ["move", 485]], [47, ["fire", 3825]], [53, ["move", 3771]], [62, ["hold", 6906]], [90, ["move", 3771]], [92, ["strafe", 3771, 6970]], [102, ["hold", 6906]], [108, ["hold", 3667]], [121, ["hold", 6906]], [205, ["hold", 3667]], [223, ["strafe", 6715, 3841]], [230, ["hold", 3841]], [232, ["look", 84]], [235, ["strafe", 3771, 3841]], [236, ["strafe", 6970, 3841]], [244, ["strafe", 6970, 1670]]], [[0, ["hold", 3119]], [2, ["move", 908]], [41, ["strafe", 908, 6906]], [66, ["he", 3667]], [72, ["hold", 6906]], [90, ["strafe", 908, 6906]], [98, ["hold", 6906]], [221, ["flash", 3733]], [227, ["look", 0]], [228, ["strafe", 3479, 6906]], [229, ["look", 75]], [230, ["strafe", 3479, 6906]], [231, ["look", 95]], [232, ["look", 104]], [233, ["look", 105]], [235, ["strafe", 3479, 6906]], [239, ["strafe", 3771, 6970]], [251, ["strafe", 3771, 3841]], [259, ["strafe", 6970, 3841]], [265, ["strafe", 6970, 1670]], [269, ["strafe", 1670, 2210]], [272, ["move", 7193]], [275, ["move", 4547]]], [[0, ["hold", 3119]], [4, ["move", 3479]], [48, ["strafe", 3479, 6906]], [69, ["hold", 6970]], [90, ["strafe", 3479, 6906]], [102, ["move", 1151]], [103, ["hold", 6906]], [108, ["hold", 3667]], [121, ["hold", 6906]], [221, ["move", 4547]], [230, ["hold", 6906]], [232, ["look", 129]], [235, ["move", 4547]]], [[0, ["hold", 3119]], [6, ["move", 3621]], [66, ["strafe", 3621, 6970]], [67, ["hold", 6970]], [90, ["strafe", 3621, 6970]], [108, ["hold", 3667]], [121, ["hold", 6906]], [205, ["hold", 3667]], [223, ["strafe", 3621, 6970]], [225, ["hold", 6906]], [232, ["look", 146]], [233, ["look", 117]], [235, ["strafe", 3621, 6970]], [237, ["smoke", 2438]], [243, ["strafe", 3771, 6970]], [244, ["strafe", 3771, 3841]], [249, ["strafe", 6970, 3841]], [256, ["strafe", 6970, 2210]], [263, ["move", 4547]]], [[0, ["hold", 3119]], [8, ["move", 3479]], [59, ["strafe", 3479, 6970]], [75, ["move", 658]], [76, ["strafe", 3479, 6970]], [83, ["move", 6095]], [84, ["strafe", 3479, 6970]], [108, ["move", 6666]], [116, ["hold", 3667]], [121, ["hold", 6906]], [205, ["hold", 3667]], [223, ["strafe", 3771, 6970]], [231, ["look", 179]], [232, ["look", 123]], [235, ["strafe", 3771, 6970]], [246, ["strafe", 6970, 1670]], [251, ["strafe", 6970, 3841]], [252, ["strafe", 6970, 1670]], [254, ["move", 4547]]]], "B5": [[[0, ["move", 3479]], [42, ["strafe", 3479, 6906]], [64, ["smoke", 7838]], [70, ["hold", 6906]], [78, ["strafe", 6702, 6906]], [82, ["hold", 3667]], [108, ["walk", 5824, 3473]], [139, ["hold", 3473]], [144, ["walk", 5551, 3473]], [152, ["hold", 3473]], [158, ["strafe", 5918, 3473]], [174, ["strafe", 8595, 3473]], [181, ["strafe", 3473, 3595]], [190, ["hold", 3473]], [246, ["strafe", 3473, 3595]], [250, ["strafe", 3595, 7090]], [267, ["strafe", 7090, 7369]], [280, ["strafe", 7390, 6796]], [299, ["strafe", 1646, 6796]], [308, ["hold", 6796]], [327, ["strafe", 1646, 7390]], [328, ["hold", 7390]], [335, ["hold", 1775]]], [[0, ["hold", 3119]], [2, ["move", 6426]], [44, ["strafe", 6426, 6906]], [67, ["hold", 6906]], [68, ["smoke", 2438]], [74, ["strafe", 6426, 6906]], [75, ["hold", 6906]], [78, ["strafe", 6716, 6906]], [83, ["hold", 3667]], [108, ["walk", 5820, 3473]], [144, ["walk", 5547, 3473]], [158, ["strafe", 5918, 3473]], [176, ["strafe", 8595, 3473]], [183, ["strafe", 3473, 3595]], [192, ["hold", 3473]], [245, ["strafe", 3473, 3595]], [260, ["strafe", 3595, 7090]], [271, ["strafe", 7090, 7521]], [284, ["strafe", 7390, 6796]], [304, ["strafe", 1725, 6796]], [321, ["hold", 6796]], [327, ["hold", 3872]]], [[0, ["hold", 3119]], [4, ["move", 6280]], [46, ["strafe", 6280, 6906]], [64, ["he", 3667]], [70, ["strafe", 6280, 6906]], [75, ["hold", 6906]], [77, ["strafe", 6280, 6906]], [78, ["hold", 6906]], [108, ["walk", 5822, 3473]], [134, ["hold", 3473]], [144, ["walk", 5564, 3473]], [155, ["hold", 3473]], [158, ["strafe", 5918, 3473]], [170, ["strafe", 8595, 3473]], [177, ["strafe", 6370, 3643]], [182, ["hold", 3473]], [245, ["move", 1406]]], [[0, ["hold", 3119]], [6, ["move", 6281]], [51, ["strafe", 6281, 6906]], [61, ["fire", 3825]], [67, ["strafe", 6281, 6906]], [80, ["hold", 6906]], [108, ["walk", 5796, 3473]], [130, ["hold", 3473]], [144, ["walk", 5563, 3473]], [158, ["strafe", 5918, 3473]], [172, ["strafe", 8595, 3473]], [179, ["strafe", 6370, 6374]], [188, ["move", 8601]], [189, ["strafe", 6370, 6374]], [197, ["hold", 3473]], [246, ["strafe", 6370, 6374]], [268, ["move", 6673]], [275, ["he", 1549]], [281, ["strafe", 3643, 4020]], [285, ["move", 1436]], [293, ["move", 1406]]], [[0, ["hold", 3119]], [8, ["move", 6099]], [52, ["strafe", 6099, 6906]], [81, ["hold", 6906]], [108, ["walk", 5552, 3473]], [124, ["smoke", 3473]], [130, ["hold", 3473]], [144, ["walk", 2913, 3473]], [158, ["strafe", 5918, 3473]], [167, ["strafe", 8595, 3473]], [174, ["strafe", 3473, 6370]], [179, ["hold", 3473]], [246, ["strafe", 3473, 6370]], [250, ["move", 6366]], [257, ["fire", 7484]], [263, ["strafe", 6370, 3643]], [267, ["strafe", 3643, 6796]], [294, ["strafe", 1725, 7390]], [296, ["move", 1436]], [302, ["move", 1406]], [311, ["use"]], [327, ["strafe", 4295, 3643]], [338, ["strafe", 1406, 1406]], [347, ["hold", 1406]]]]}')
TIME_SCALE = 1.0
_e4 = SCRIPTS["B3"][4]
pass
GATE = {3825: "BANANA_CAR_FIRE"}
POSTPLANT = False
RUSH_DEFUSER = False
T_SAVE = False
POST_SPOTS = {0: (7956, 7885), 1: (8202, 7885), 2: (1895, 7774), 3: (7187, 7886), 4: (4962, 7885)}
FORCE_SCRIPT = 'B3'
T_ORDER = ["B3", "B2", "A2", "B1", "A1", "A3", "B5", "B4", "A4"]
INSTANT = ("smoke", "flash", "he", "fire", "knife", "switch", "drop_c4")

def pick_script(obs, memory):
    if FORCE_SCRIPT: return FORCE_SCRIPT
    mm = memory.setdefault("match_memory", {})
    m = obs.get("match", {}); prev = m.get("previous")
    if obs["turn"] == 0:
        if prev and mm.get("last_side") == "T" and mm.get("last_round") == prev.get("round"):
            won = prev.get("winner") == m.get("team")
            hist = mm.setdefault("hist", {})
            sc = mm.get("last_script")
            h = hist.setdefault(sc, [0, 0]); h[0 if won else 1] += 1
            if won: mm["idx"] = mm.get("idx", 0)
            else: mm["idx"] = (mm.get("idx", 0) + 1) % len(T_ORDER)
        mm["last_side"] = "T"; mm["last_round"] = m.get("round"); mm["last_script"] = T_ORDER[mm.get("idx", 0)]
    return mm.get("last_script", T_ORDER[0])

def me_has_use(obs):
    me = obs["me"]
    return bool(me.get("has_c4") and me.get("use_site"))

def script_decide(obs, memory, name, role):
    ev = SCRIPTS[name][role]
    k = int((obs["turn"] - 10) / TIME_SCALE)
    cur = -1
    for i, (tk, a) in enumerate(ev):
        if tk <= k: cur = i
        else: break
    if cur < 0: return {}
    if cur == len(ev) - 1 and k - ev[cur][0] > 40 and not obs.get("site"):
        tgt = SITE_A if name.startswith("A") else SITE_B
        if me_has_use(obs): return {"action": ["use"]}
        return {"action": ["move", tgt]}
    done = memory.setdefault("done", [])
    if ev[cur][1][0] in INSTANT:
        a = ev[cur][1]
        if cur not in done:
            if len(a) > 1 and a[1] in GATE and GATE[a[1]] not in obs["me"].get("lineups", []) and k - ev[cur][0] < 15:
                j = cur - 1
                while j >= 0 and ev[j][1][0] in INSTANT: j -= 1
                return {"action": ev[j][1]} if j >= 0 else {}
            done.append(cur); return {"action": a}
        j = cur - 1
        while j >= 0 and ev[j][1][0] in INSTANT: j -= 1
        return {"action": ev[j][1]} if j >= 0 else {}
    return {"action": ev[cur][1]}

# ---------------- T plan (banana B take, staged) ----------------
T_STAGE = {0: 3479, 1: 3479, 2: 3479, 3: 3621, 4: 3479}
T_GO = {1: 33.0, 2: 33.0, 3: 33.5, 0: 37.0, 4: 38.0}
T_PUSH = {
    0: [(6970, 3841), (6970, 1670), (1670, 4962), (7610, 7949), (4547, 4547)],
    1: [(908, 6906), (3771, 6970), (6970, 1670), (1670, 2210), (4547, 4547)],
    2: [(6420, 6906), (3771, 6970), (6970, 1670), (1670, 2210), (4547, 4547)],
    3: [(6665, 3841), (3771, 3841), (6970, 7610), (7710, 7949), (4547, 4547)],
    4: [(3771, 6970), (6970, 1670), (1670, 4962), (7949, 4547), (4547, 4547)],
}
T_POST = {0: (4962, 4962), 1: (7885, 7885), 2: (7885, 7885), 3: (6970, 6970), 4: (4547, 4547)}
T_THROWS = {
    "T_STONE_POP_FLASH": ("flash", 3733), "B_CT_SMOKE": ("smoke", 7838),
    "B_COFFINS_SMOKE": ("smoke", 2438), "BANANA_FLASH": ("flash", 3667),
}
T_THROW_SEAT = {1: ["T_STONE_POP_FLASH"], 2: ["B_CT_SMOKE"], 3: ["B_COFFINS_SMOKE"], 0: ["BANANA_FLASH"], 4: []}

def t_decide_old(obs, memory):
    me = obs["me"]; sid = me["id"]; turn = obs["turn"]
    t = (turn - 10) * 0.2
    en = _enemies(obs)
    if en:
        best = max(en, key=lambda c: (c.get("exposure", 0), c.get("hit_pct", 0)))
        memory["lastz"] = "A" if best["pos"][0] >= 850 else "B"
        return {"action": ["shoot", best["id"]]}
    if obs.get("site"):
        tgt, aim = T_POST.get(sid, (4547, 4547))
        if obs["site"] == "A":
            return {"action": ["hold", 1509]}
        if me["node"] != tgt:
            return {"action": ["strafe", tgt, aim]}
        return {"action": ["hold", aim]}
    if me.get("use_site") and me.get("has_c4"):
        return {"action": ["use"]}
    if t < 0: return {}
    go = T_GO[sid]
    if t < go:
        st = T_STAGE[sid]
        if me["node"] != st:
            return {"action": ["strafe", st, 6906]} if t > 8 else {"action": ["move", st]}
        return {"action": ["hold", 6906]}
    # utility
    have = {"flash": me.get("flash", 0) > 0, "smoke": bool(me.get("smoke"))}
    for ln in T_THROW_SEAT[sid]:
        kind, tgt = T_THROWS[ln]
        if ln in me.get("lineups", []) and have[kind] and ln not in memory.setdefault("thrown", []):
            memory["thrown"].append(ln)
            return {"action": [kind, tgt]}
    wps = T_PUSH[sid]
    i = memory.get("wp", 0)
    if i < len(wps) and me["node"] == wps[i][0]:
        if memory.get("wp_since") is None: memory["wp_since"] = t
        if t - memory["wp_since"] >= 0.4:
            i += 1; memory["wp"] = i; memory["wp_since"] = None
    elif memory.get("wp_t", go) is not None and t - memory.get("wp_t", go) > 5.0 and i < len(wps):
        i += 1; memory["wp"] = i
    if memory.get("wp_last") != i:
        memory["wp_last"] = i; memory["wp_t"] = t
    if me.get("has_c4"):
        if t < go + 8: 
            return {"action": ["strafe", 3771, 6970]}
        return {"action": ["move", SITE_B]}
    if i >= len(wps):
        return {"action": ["hold", 4547]}
    node, aim = wps[i]
    return {"action": ["strafe", node, aim]}

# ---------------- CT plan ----------------
# (run node, hold node, aim node, arrive-knife)
CT_SETUPS = {
    "fwd": {"pos": {5: (4029, 1162), 6: (6823, 3667), 7: (6796, 1509), 8: (3643, 3643), 9: (3473, 5550)},
            "rot": {"B": {7: (2210, 1670), 8: (2210, 1670), 9: (2210, 4962)}, "A": {5: (6796, 1509), 6: (6796, 1509)}}},
    "stack": {"pos": {5: (4029, 1162), 6: (3841, 1162), 7: (1843, 7207), 8: (3643, 3643), 9: (4947, 1670)},
              "rot": {"B": {}, "A": {5: (6796, 1509), 6: (6796, 1509), 7: (6796, 1509), 9: (6796, 1509)}}},
}
CT_SETUPS["split"] = {"pos": {5: (4029, 1162), 6: (4947, 1670), 7: (6796, 1509), 8: (3643, 3643), 9: (4947, 1670)},
              "rot": {"B": {7: (2210, 1670), 8: (2210, 1670)}, "A": {5: (6796, 1509), 9: (6796, 1509)}}}
CT_SETUPS["retake"] = {"pos": {5: (7842, 1670), 6: (2210, 1670), 7: (7843, 1670), 8: (7840, 1670), 9: (7838, 1670)}, "rot": {"A": {}, "B": {}}}
FORCE_CT = "split"
CT_POS = CT_SETUPS["fwd"]["pos"]
CT_VIA = {7: [7390, 6370], 8: [7521, 1725]}
RET = {"A": {5: 1406, 6: 1406, 7: 1406, 8: 1406, 9: 1406}, "B": {}}

def zone_of(pos):
    return "A" if pos[0] >= 850 else "B"

def say_ok(obs):
    return obs["turn"] >= obs["me"].get("radio_ready", 0)

def ct_decide(obs, memory):
    me = obs["me"]; sid = me["id"]; turn = obs["turn"]
    t = (turn - 10) * 0.2
    en = _enemies(obs)
    out = {}
    # threat tracking
    for m in obs.get("radio", []):
        tx = m.get("text", "")
        if tx in ("ROTATE A", "ROTATE B"):
            memory["threat"] = tx[-1]; memory["threat_t"] = turn
    if en:
        z = zone_of(en[0]["pos"])
        if memory.get("threat") != z or turn - memory.get("threat_t", -99) > 30:
            if say_ok(obs): out["say"] = "ROTATE " + z
        memory["threat"] = z; memory["threat_t"] = turn; memory["lastz"] = z
    if not en:
        for f in obs.get("footsteps", []):
            if not isinstance(f, dict): continue
            p = f.get("pos")
            if not p: continue
            z = None
            if p[1] >= 560 and p[0] >= 640: z = "A"
            elif p[1] <= 520 and 540 <= p[0] <= 760: z = "B"
            if z and (memory.get("threat") is None or (z != memory.get("threat") and turn - memory.get("threat_t", 0) > 40)):
                memory["threat"] = z; memory["threat_t"] = turn; memory["lastz"] = z
                if say_ok(obs): out["say"] = "ROTATE " + z
                break
    if obs.get("site"):
        memory["threat"] = obs["site"]
    th = memory.get("threat")
    if en:
        best = max(en, key=lambda c: (c.get("exposure", 0), c.get("hit_pct", 0)))
        if not _tk_block(obs, best):
            out["action"] = ["shoot", best["id"]]; return out
    if obs.get("site"):
        tgt = SITE_A if obs["site"] == "A" else SITE_B
        if me.get("use_site"):
            out["action"] = ["use"]; return out
        out["action"] = ["move", tgt]; return out
    if t < 0: return out
    setup = CT_SETUPS[memory.get("ctsetup") or FORCE_CT]
    node, aim = setup["pos"][sid]
    rot = setup["rot"].get(th, {}).get(sid) if th else None
    if rot and t > 8:
        if me["node"] != rot[0]:
            out["action"] = ["move", rot[0]]
        else:
            out["action"] = ["hold", rot[1]]
        return out
    # initial deployment: knife-run to position
    if me["node"] != node:
        if t < 9 and not me.get("knife") and node not in (1843, 4947):
            out["action"] = ["knife"]; return out
        if t < 9:
            out["action"] = ["move", node]; return out
        if me.get("knife"):
            out["action"] = ["switch"]; return out
        out["action"] = ["strafe", node, aim]; return out
    if me.get("knife"):
        out["action"] = ["switch"]; return out
    out["action"] = ["hold", aim]; return out

def dead_decide(obs, memory):
    me = obs["me"]
    if memory.get("said_dead") or obs["turn"] < me.get("radio_ready", 0):
        return {}
    memory["said_dead"] = True
    z = memory.get("lastz")
    if z: return {"say": "ROTATE " + z}
    return {}

def sid_is_two(me):
    return me["id"] == 2

def pairing(obs):
    me = obs["me"]; side = me["side"]
    pr = obs["board"]["side_prices"]["T" if side == 0 else "CT"]
    rifle = pr["rifle"]
    allp = [(me["cash"], me["id"], me.get("primary"))] + [(t["cash"], t["id"], t.get("primary")) for t in obs.get("teammates", []) if "cash" in t]
    needy = sorted([(c, i) for c, i, p in allp if not p and c < rifle + 650])
    donors = sorted([(c, i) for c, i, p in allp if c >= 2 * rifle + 1500], reverse=True)
    pairs = {}
    for k in range(min(len(needy), len(donors))):
        pairs[donors[k][1]] = needy[k][1]
    return pairs

def t_utils(sid):
    return {1: ["flash", "smoke"], 2: ["smoke"], 3: ["smoke"], 4: ["fire"], 0: ["flash"]}.get(sid, [])

PISTOL_SETUP = "split"

FORCE_PLAN = None
def plan_track(obs, memory):
    me = obs["me"]; m = obs.get("match", {})
    if FORCE_PLAN: memory["plan"] = FORCE_PLAN
    for r in obs.get("radio", []) or []:
        try:
            tx = str(r.get("text", "")).strip().upper()
        except Exception:
            continue
        if tx in ("PLAN A", "ATTACK A") and obs["turn"] < 120: memory["plan"] = "A"
        elif tx in ("PLAN B", "ATTACK B") and obs["turn"] < 120: memory["plan"] = "B"
    if obs["turn"] == 0 and me.get("side") == 0 and obs["phase"] == "buy":
        try:
            mm = memory.setdefault("match_memory", {})
            prev = m.get("previous"); rd = m.get("round", 1)
            if prev and mm.get("tr") is not None and mm.get("tr") == prev.get("round"):
                won = prev.get("winner") == m.get("team")
                if won: mm["tstreak"] = 0
                elif mm.get("tfull"): mm["tstreak"] = mm.get("tstreak", 0) + 1
                if mm.get("tstreak", 0) >= 6:
                    mm["tauto"] = "A" if mm.get("tauto", "B") == "B" else "B"
                    mm["tstreak"] = 0
            mm["tr"] = rd
            mm["tfull"] = bool((me.get("primary") and me.get("primary") != "pistol") or me.get("cash", 0) >= 3700)
            if rd in (1, m.get("half_length", 12) + 1): mm["tfull"] = False
            if mm.get("tauto") == "A":
                memory["plan"] = "A"; memory["auto_plan"] = True
        except Exception:
            pass

def decide(obs, memory):
    me = obs["me"]
    try: plan_track(obs, memory)
    except Exception: pass
    if obs["turn"] == 0:
        m = obs.get("match", {})
        hl = m.get("half_length", 12)
        rd = m.get("round", 1)
        if m.get("mode") == "pro" and rd in (1, hl + 1) and m.get("starting_cash", 800) <= 800 and me["cash"] <= 800:
            memory["ctsetup"] = PISTOL_SETUP
        else:
            memory["ctsetup"] = None
    if obs["phase"] == "buy":
        out = {}
        if me["side"] == 0:
            if obs["turn"] == 0:
                memory["script"] = pick_script(obs, memory)
                if me.get("has_c4"):
                    memory["role"] = 2; out["say"] = "BOMB"
            for m in obs.get("radio", []):
                if m.get("text") == "BOMB" and sid_is_two(me) and "role" not in memory:
                    memory["role"] = m["sender"]
        if obs["turn"] == 0:
            items = buy_plan(obs, memory)
            try:
                _m0 = obs.get("match", {})
                if me["side"] == 1 and _m0.get("round", 1) in (3, 5) and not (me.get("primary") and me.get("primary") != "pistol"):
                    items = []   # captain plan: R3 unified eco, R4 all full-buy
            except Exception:
                pass
            if T_SAVE and me["side"] == 0 and not (me.get("primary") and me.get("primary") != "pistol"):
                _m = obs.get("match", {}); _hl = _m.get("half_length", 12)
                if _m.get("round", 1) not in (1, _hl + 1) and me["cash"] < 3300 and _m.get("starting_cash", 800) <= 800 and _m.get("round", 1) <= 2 * _hl:
                    memory["saving"] = True
                    items = []
            pairs = pairing(obs)
            memory["pairs"] = pairs
            if me["id"] in pairs.values():
                items = [x for x in items if x not in ("rifle", "smg", "awp")]
                items = ["armor"] + [x for x in items if x not in ("armor", "helmet")][:3]
                memory["defer"] = False
            elif me["side"] == 0:
                memory["defer"] = True
                memory["rest"] = [x for x in items if x not in ("rifle", "smg")]
                items = [x for x in items if x in ("rifle", "smg")]
                if not items: items = []
            if items: out["action"] = ["buy"] + items
        elif obs["turn"] == 1:
            tid = memory.get("pairs", {}).get(me["id"])
            if tid is not None:
                out["action"] = ["buy_for", tid, "rifle"]
        elif obs["turn"] == 3 and me["side"] == 0 and not memory.get("saving"):
            role = me["id"]
            ut = t_utils(role)
            cash = me["cash"]
            has_primary = bool(me.get("primary")) and me.get("primary") != "pistol"
            if has_primary:
                its = list(ut) + ["armor", "helmet", "flash", "smoke"]
            elif cash >= 800 and cash < 1000:
                its = (["armor"] if role == 0 else list(ut) + ["flash"])
            else:
                its = ["armor"] + list(ut)
            out["action"] = ["buy"] + its
        return out
    if not me.get("hp"):
        return dead_decide(obs, memory)
    if me["side"] == 0:
        return t_decide(obs, memory)
    return ct_decide(obs, memory)



# ---------------- Team T plan v1 (captain): banana, POP0 at k=88 ----------------
TV1 = True
WAIT_KILL = False
FIRE_UNTIL = 152
EARLY_GO = False
WAIT_MAX = 50
def t_v1_core(obs, memory):
    me = obs["me"]; turn = obs["turn"]; k = turn - 10
    for m in obs.get("radio", []):
        tx = str(m.get("text", ""))
        if tx == "POP0" and "pop" not in memory:
            memory["pop"] = turn; memory["pop_self"] = False
        if tx in ("POP1", "GO1") and "go1" not in memory:
            memory["go1"] = turn
        if tx.startswith("SMK 7838") and "smk" not in memory:
            memory["smk"] = turn
    dead = memory.setdefault("dead", [])
    for ev in obs.get("killfeed", []) or []:
        try:
            if ev.get("victim") not in dead: dead.append(ev.get("victim"))
        except Exception:
            pass
    out = {}
    if k < 35:
        return out
    pop = memory.get("pop")
    if pop is None:
        if k < 95:
            if me["node"] != 908: return {"action": ["move", 908]}
            return {"action": ["hold", 6906]}
        # k >= 88 : throw pop flash and call
        if not memory.get("thrown") and me.get("flash", 0) > 0 and "T_STONE_POP_FLASH" in me.get("lineups", []) \
                and not me.get("throwing") and turn >= me.get("next_throw_turn", 0):
            memory["thrown"] = True
            memory["pop"] = turn; memory["pop_self"] = True
            res = {"action": ["flash", 3733]}
            if say_ok(obs): res["say"] = "POP0"
            return res
        if k >= 115 or memory.get("thrown"):
            memory["pop"] = turn; memory["pop_self"] = False
            if say_ok(obs) and not memory.get("said_pop"):
                memory["said_pop"] = True; return {"say": "POP0", "action": ["hold", 6906]}
        else:
            if me["node"] != 908: return {"action": ["move", 908]}
            if k >= 100 and not memory.get("said_pop") and say_ok(obs):
                memory["said_pop"] = True
                return {"say": "POP0", "action": ["hold", 6906]}
            return {"action": ["hold", 6906]}
        pop = memory["pop"]
    dt = turn - pop
    carrier = bool(me.get("has_c4"))
    delay = 8 if memory.get("pop_self") else 2
    if carrier: delay += 12
    if dt < delay:
        return {"action": ["hold", 6906]}
    if obs.get("site") == "B":
        if (not memory.get("smoked2") and me.get("smoke") and turn >= max(250, memory.get("smk", 0) + 100)
                and not me.get("throwing") and turn >= me.get("next_throw_turn", 0) and me["node"] == 7956):
            memory["smoked2"] = turn
            return {"action": ["smoke", 7838]}
        aim_p = 8506
        for f in obs.get("footsteps", []) or []:
            if isinstance(f, dict) and f.get("side") is not None and f.get("side") != me["side"] and f.get("node") is not None:
                aim_p = f["node"]; memory["fs_aim"] = aim_p; memory["fs_t"] = turn; break
        else:
            if memory.get("fs_aim") is not None and turn - memory.get("fs_t", -99) < 15: aim_p = memory["fs_aim"]
        if me["node"] != 7956: return {"action": ["strafe", 7956, aim_p]}
        return {"action": ["hold", aim_p]}
    if carrier and me.get("use_site"):
        return {"action": ["use"]}
    d = dt - delay
    if memory.get("pop_adj"): d = turn - memory["pop_adj"]
    go1 = memory.get("go1")
    stage = memory.get("stage", 0)
    # stage 0: 3771 -> 6906
    if stage == 0 and WAIT_KILL and not memory.get("wait_done"):
        if (5 in dead or 6 in dead) or d > WAIT_MAX:
            memory["wait_done"] = True; memory["pop_adj"] = turn
        else:
            if me["node"] != 6468: return {"action": ["strafe", 6468, 3771]}
            return {"action": ["hold", 3771]}
    if stage == 0:
        if me["node"] == 3771 or d > 30: memory["stage"] = 1; stage = 1
        else: return {"action": ["strafe", 3771, 6906]}
    if stage == 1:
        if me["node"] == 6906 or d > 60: memory["stage"] = 2; stage = 2; memory["st2"] = turn
        elif turn < FIRE_UNTIL:
            if me["node"] != 3771: return {"action": ["strafe", 3771, 6906]}
            return {"action": ["hold", 6906]}
        else: return {"action": ["strafe", 6906, 3841]}
    if stage == 2:
        ready = (go1 is not None or d > 85 or (turn - memory["st2"]) > 50) and (turn >= 200 or go1 is not None)
        if EARLY_GO and not ready and 5 in dead and 6 in dead and turn >= 140:
            ready = True; memory["early"] = turn
            if "go1" not in memory: memory["go1"] = turn
        if ready:
            memory["stage"] = 3; stage = 3; memory["st3"] = turn
        else:
            smk = memory.get("smk")
            if smk is None and turn < 175:
                if me["node"] != 6906: return {"action": ["strafe", 6906, 1670]}
                return {"action": ["hold", 1670]}
            if smk is not None and turn - smk < 20:
                if me["node"] != 6906: return {"action": ["strafe", 6906, 1670]}
                return {"action": ["hold", 1670]}
            if me["node"] != 6961: return {"action": ["strafe", 6961, 1670]}
            if (smk is None and not memory.get("smoked") and me.get("smoke") and "B_CT_CAR_SMOKE" in me.get("lineups", [])
                    and not me.get("throwing") and turn >= me.get("next_throw_turn", 0)):
                memory["smoked"] = turn; memory["smk"] = turn
                res = {"action": ["smoke", 7838]}
                if say_ok(obs): res["say"] = "SMK 7838"
                return res
            return {"action": ["hold", 1670]}
    if carrier:
        if me.get("use_site"): return {"action": ["use"]}
        return {"action": ["move", SITE_B]}
    if me["node"] != 1670 and memory.get("stage3") != 1:
        return {"action": ["strafe", 1670, 7956]}
    memory["stage3"] = 1
    aim_in = 1843 if (5 in dead and 6 in dead) else 7956
    if me["node"] != 7187: return {"action": ["strafe", 7187, aim_in]}
    return {"action": ["hold", aim_in]}


def t_v1(obs, memory):
    res = t_v1_core(obs, memory)
    if memory.get("early") and not memory.get("said_go") and say_ok(obs):
        memory["said_go"] = True
        res = dict(res); res["say"] = "GO1"
        return res
    if "pop" in memory and not memory.get("said_pop") and (memory.get("pop_self") or obs["turn"] - 10 >= 100) and say_ok(obs) and obs["turn"] >= 20:
        memory["said_pop"] = True
        res = dict(res); res["say"] = "POP0"
    return res

def t_decide(obs, memory):
    me = obs["me"]; sid = me["id"]; turn = obs["turn"]
    # role: carrier plays script seat 2, seat 2 non-carrier plays carrier's role
    if turn < 10:
        return {}
    if "role" not in memory:
        memory["role"] = sid
    en = _enemies(obs)
    if en and not (turn - 10 >= 300 and not obs.get("site") and turn % 3 == 0):
        best = max(en, key=lambda c: (c.get("exposure", 0), c.get("hit_pct", 0)))
        memory["lastz"] = "A" if best["pos"][0] >= 850 else "B"
        if not _tk_block(obs, best):
            return {"action": ["shoot", best["id"]]}
        memory["tkskip"] = memory.get("tkskip", 0) + 1
    snd = _sounds(obs)
    if snd:
        if RUSH_DEFUSER and snd[0].get("node") is not None and turn % 2 == 1:
            return {"action": ["move", snd[0]["node"]]}
        return {"action": ["shoot", snd[0]["id"]]}
    if me.get("move_blocked") and not obs.get("site"):
        memory["blk"] = memory.get("blk", 0) + 1
    else:
        memory["blk"] = 0
    if memory.get("retreat_until", 0) > turn:
        return {"action": ["move", 908]}
    if memory.get("blk", 0) >= 12 and sid > 1 and sid % 2 == 0:
        memory["retreat_until"] = turn + 8; memory["blk"] = 0
        return {"action": ["move", 908]}
    if memory.get("blk", 0) >= 3 and me.get("has_c4") and turn >= 180 and not obs.get("site") and TV1:
        # 带包互卡死锁: 放弃6906站位, 直接绕6961去包点
        memory["stage"] = 3; memory["st3"] = turn; memory["stage3"] = 1
        if me["node"] != 6961 and memory.get("blk", 0) < 14:
            return {"action": ["move", 6961]}
        return {"action": ["move", SITE_B]}
    if memory.get("blk", 0) >= 4 and turn % 2 == 0:
        return {"action": ["move", "right" if sid % 2 else "left", 12.5]}
    if obs.get("site") == "B" and POSTPLANT:
        spot = POST_SPOTS.get(sid, (7956, 7885))
        if me["node"] != spot[0]:
            return {"action": ["move", spot[0]]}
        return {"action": ["hold", spot[1]]}
    if me.get("use_site") and me.get("has_c4") and not obs.get("site"):
        return {"action": ["use"]}
    name = memory.get("script") or "B3"
    k = turn - 10
    if not obs.get("site") and k >= 170:
        tgt = SITE_A if name.startswith("A") else SITE_B
        if me.get("has_c4") and k >= 230:
            if me.get("use_site"): return {"action": ["use"]}
            return {"action": ["move", tgt]}
        dc = obs.get("dropped_c4")
        if dc is not None and not me.get("has_c4") and k < 420:
            node = dc if isinstance(dc, int) else (dc.get("node") if isinstance(dc, dict) else None)
            if node is not None: return {"action": ["move", node]}
        if k >= 330:
            if me.get("has_c4"):
                if me.get("use_site"): return {"action": ["use"]}
            return {"action": ["move", tgt]}
    if memory.get("plan") == "A":
        try:
            memory["script"] = "A4"
            return script_decide(obs, memory, "A4", memory["role"])
        except Exception:
            pass
    if TV1:
        return t_v1(obs, memory)
    return script_decide(obs, memory, name, memory["role"])
