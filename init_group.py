from pathlib import Path
from secrets import token_bytes
root=Path(__file__).parent
host=root/'unit.py'
chip=root/'src/unit.h'
if host.exists() or chip.exists():
    raise SystemExit('Existing group preserved')
key=token_bytes(8)
host.write_text(f"UNIT={key!r}\nFIRST='USB'\n")
chip.write_text("const uint8_t unit[]={"+','.join(map(str,key))+"};\n")
