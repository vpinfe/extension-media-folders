from pathlib import Path

from common import i18n

i18n.own("ext.media_folders",
         Path(__file__).resolve().parents[1] / "i18n")
