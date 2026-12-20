"""Check SketchTree V12.5 and refresh the web pages without changing stroke order."""
import sys
from pipeline.layers.run import main

if __name__ == '__main__':
    main(['--verify', *sys.argv[1:]])
