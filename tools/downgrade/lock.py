import sys

from vitakit.downgrade.lock import *  # noqa: F403
from vitakit.downgrade.lock import main

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
