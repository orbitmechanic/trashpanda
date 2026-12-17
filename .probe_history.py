import sys, time
sys.argv = ['t']
import trashpanda as tp

MARK = "p" + "robecar" + "rot13"
url = f"https://{MARK}.example.org/"
b = tp.find_browser(None)
tp.open_tab(b, url)
