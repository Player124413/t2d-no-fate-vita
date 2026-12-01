import sys

from vitakit.builder.make import main, make  # noqa: F401  (pipeline.py calls make.make)

if __name__ == '__main__':
    sys.exit(main())
