#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Gives Space Rabbit, the browser, its picture and description in the Ports list.
  listing.py <ports folder> [remove]
Changes only the browser's own entry. gamelist.xml itself is only edited when
EmulationStation is not running, or to remove the entry."""
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

PATH = "./Browser.sh"
INFO = {
    "name": "Space Rabbit",
    "desc": "A web browser made for the Pocket Duo. The page fills the top "
            "screen; tabs, bookmarks, search and the video player are on the "
            "bottom one. Left stick moves the pointer, A clicks, X searches. "
            "Blocks ads and trackers, and keeps dangerous sites away. "
            "Needs the YouTube app.",
    "image": "./images/browser.png",
    "genre": "Web browser",
    "releasedate": "20261224T000000",
}


API = os.environ.get("DUO_API", "http://127.0.0.1:1234")
WEB = urllib.request.build_opener(urllib.request.ProxyHandler({}))
HERE = os.path.dirname(os.path.abspath(__file__))
TEXT = ("name", "desc", "genre", "releasedate")


def ask(path, data=None, kind="application/json"):
    req = urllib.request.Request(API + path, data=data, headers={
        "Content-Type": kind} if data else {})
    with WEB.open(req, timeout=10) as r:
        return r.read()


def entry():
    """The browser as EmulationStation knows it, or None."""
    data = json.loads(ask("/systems/ports/games").decode("utf-8", "replace"))
    if isinstance(data, dict):
        data = data.get("games") or list(data.values())
    return next((g for g in data if isinstance(g, dict) and os.path.basename(
        str(g.get("path"))) == os.path.basename(PATH)), None)


def tell():
    """Changes the entry through EmulationStation itself. Its own copy of a
    game that was played wins over gamelist.xml, so editing that file while
    it runs does not last."""
    game = entry()
    if game is None:                      # a new file: let ES find it
        ask("/reloadgames")
        for _ in range(30):
            time.sleep(1)
            try:
                game = entry()
            except (OSError, ValueError):
                continue
            if game:
                break
        else:
            return "Space Rabbit is not in the Ports list yet. Update the games " \
                   "list on the Duo, then run this again."
    url = "/systems/ports/games/" + str(game["id"])
    with open(os.path.join(HERE, "browser.png"), "rb") as f:
        jobs = [(url, json.dumps({k: INFO[k] for k in TEXT}).encode(),
                 "application/json"),
                (url + "/media/image", f.read(), "image/png")]
    for job in jobs:
        try:
            ask(*job)
        except urllib.error.HTTPError as e:
            if e.code != 404:             # also its answer to "no change"
                raise
    time.sleep(1)
    now = entry() or {}
    missing = [n for k, n in (("desc", "description"), ("image", "picture"))
               if not now.get(k) or (k == "desc" and now[k] != INFO[k])]
    return "MISSING: " + " and ".join(missing) if missing else \
        "description and picture are in place"


def main(ports, remove):
    if not remove:
        try:
            print("Games list:", tell())
            return
        except (OSError, ValueError, KeyError) as e:
            print("Games list: EmulationStation did not answer (%s)" % e)
    file = os.path.join(ports, "gamelist.xml")
    picture = os.path.join(ports, INFO["image"])
    root = ET.Element("gameList")
    if os.path.exists(file) and os.path.getsize(file):
        parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
        try:
            root = ET.parse(file, parser).getroot()
        except ET.ParseError as e:
            sys.exit("gamelist.xml could not be read, left as it is: %s" % e)
    game = next((g for g in root.iter("game")
                 if (g.findtext("path") or "").strip() == PATH), None)
    if remove:
        if game is None:
            return
        root.remove(game)
        if os.path.exists(picture):
            os.remove(picture)
    else:
        os.makedirs(os.path.dirname(picture), exist_ok=True)
        shutil.copyfile(os.path.join(os.path.dirname(os.path.abspath(
            __file__)), "browser.png"), picture)
        if game is None:
            game = ET.SubElement(root, "game")
            ET.SubElement(game, "path").text = PATH
        for key, value in INFO.items():
            e = game.find(key)
            if e is None:
                e = ET.SubElement(game, key)
            e.text = value
    ET.indent(root, "\t")
    ET.ElementTree(root).write(file + ".tmp", encoding="utf-8",
                               xml_declaration=True)
    os.replace(file + ".tmp", file)
    try:
        ask("/reloadgames")
    except OSError:
        pass
    print("Games list: file changed")


main(sys.argv[1], sys.argv[2:] == ["remove"])
