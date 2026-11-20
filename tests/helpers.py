import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sonar.app import App
from sonar.config import Config
from sonar.db import DB
from sonar.fixtures import FixtureTransport, load


def make_app(data=None):
    cfg = Config(data={"etherscan": {"api_key": "TESTKEY"}, **(data or {})})
    tr = FixtureTransport()
    return App(cfg, DB(":memory:"), transport=tr), tr
