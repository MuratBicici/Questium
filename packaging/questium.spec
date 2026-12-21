# pyinstaller packaging/questium.spec   ->   dist/Questium
from iumkit.packaging import build

build("questium", SPECPATH)
