"""Entry point for running Logiswitch as a module: python -m logiswitch"""

import sys

from .app import App
from .config import Config
from .logger import setup_logging


def main():
    config = Config.load()
    setup_logging(config.log_level)

    app = App()
    try:
        app.run()
    except KeyboardInterrupt:
        app.shutdown()

    sys.exit(0)


if __name__ == "__main__":
    main()
