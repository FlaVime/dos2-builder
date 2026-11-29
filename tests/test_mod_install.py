import json

from dos2builder import mod_install as mi

VANILLA = """<?xml version="1.0" encoding="UTF-8" ?>
<save>
    <header version="2" />
    <version major="3" minor="6" revision="9" build="0" />
    <region id="ModuleSettings">
        <node id="root">
            <children>
                <node id="ModOrder" />
                <node id="Mods">
                    <children>
                        <node id="ModuleShortDesc">
                            <attribute id="Folder" value="DivinityOrigins_1301db3d-1f54-4e98-9be5-5094030916e4" type="30" />
                            <attribute id="MD5" value="73d13f95607b70c953cc32e56d62b7d7" type="23" />
                            <attribute id="Name" value="Divinity: Original Sin 2" type="22" />
                            <attribute id="UUID" value="1301db3d-1f54-4e98-9be5-5094030916e4" type="22" />
                            <attribute id="Version" value="373234071" type="4" />
                        </node>
                    </children>
                </node>
            </children>
        </node>
    </region>
</save>
"""


def test_enable_and_disable_mod_in_profile(tmp_path):
    p = tmp_path / "modsettings.lsx"
    p.write_text(VANILLA, encoding="utf-8")
    assert not mi.mod_enabled(str(p))

    assert mi.set_mod_enabled(str(p), True)
    text = p.read_text(encoding="utf-8")
    assert text.startswith('<?xml version="1.0" encoding="UTF-8" ?>')
    assert mi.mod_enabled(str(p))
    # same shape the game's Mods menu writes: ModOrder/Module + Mods/ModuleShortDesc
    # ModOrder UUID, Folder (has the UUID in it) and UUID, as in the file the game writes
    assert text.count(mi.MOD_UUID) == 3 and mi.MOD_FOLDER in text
    assert "DivinityOrigins_1301db3d" in text
    assert (tmp_path / "modsettings.lsx.dos2builder.bak").read_text(encoding="utf-8") == VANILLA
    assert not mi.set_mod_enabled(str(p), True)  # already on: untouched

    assert mi.set_mod_enabled(str(p), False)
    assert not mi.mod_enabled(str(p))
    assert mi.MOD_UUID not in p.read_text(encoding="utf-8")
    assert "DivinityOrigins_1301db3d" in p.read_text(encoding="utf-8")


def test_extender_settings_keep_other_keys(tmp_path):
    bin_dir = tmp_path / "DefEd" / "bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "OsirisExtenderSettings.json").write_text(json.dumps({"Other": 1, "CreateConsole": True}))
    (bin_dir / "ScriptExtenderSettings.json").write_text("{}")  # old wrong name: removed
    mi.write_extender_settings(str(tmp_path), achievements=True, debug=False)
    data = json.loads((bin_dir / "OsirisExtenderSettings.json").read_text())
    assert data == {"Other": 1, "CreateConsole": False, "EnableAchievements": True, "EnableLogging": True,
                    "LogCompile": False}
    assert not (bin_dir / "ScriptExtenderSettings.json").exists()
