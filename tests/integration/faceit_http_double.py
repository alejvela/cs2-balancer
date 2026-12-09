import json

from requests import Response


def faceit_request(session, method, url, params=None, timeout=None):
    assert method == "GET"
    assert session.headers["Authorization"] == "Bearer test-only-token"
    if url.endswith("/players"):
        nick = params["nickname"]
        payload = {
            "player_id": nick,
            "nickname": nick,
            "games": {
                "cs2": {"game_player_id": nick, "faceit_elo": 1500, "skill_level": 5},
            },
        }
    elif url.endswith("/stats/cs2"):
        payload = {"lifetime": {"Average K/D Ratio": "1.1"}}
    elif url.endswith(("/games/cs2/stats", "/history")):
        payload = {"items": []}
    else:
        raise AssertionError(f"Unexpected endpoint {url}")
    response = Response()
    response.status_code = 200
    response._content = json.dumps(payload).encode()
    return response
