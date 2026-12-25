"""The teleop HTTP endpoints against the mock sys-botbase."""

import json
import urllib.request

from tfb.explore import Teleop


def post(url, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST")
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.load(r)


def test_input_and_reattach(mock, bot):
    tele = Teleop(bot, poll=5, port=0)
    tele.start()
    url = "http://127.0.0.1:%d/" % tele._server.server_address[1]
    try:
        assert post(url + "input", {"token": "DRIGHT"})["ok"]
        assert post(url + "reattach", {})["ok"]
        bot.sync()
        cmds = mock.inputs()
        assert cmds[0] == "click DRIGHT"
        assert cmds[-4:] == ["detachController", "setStick LEFT 0 0", "setStick RIGHT 0 0", "click UNUSED"]
        assert tele.history[-1] == "(reattach)"
    finally:
        tele.stop()
