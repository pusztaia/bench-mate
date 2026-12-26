"""How long to wait for OmniRoute (1.4): a setting in Settings -> AI (10-600 s, saved with the other AI settings), else the stack's variable
BENCHMATE_OMNIROUTE_TIMEOUT, else 300 s. A value out of range or not a number is no setting. The Settings dialog has the field and sends it."""
import testmode  # noqa: F401  (first: no connection off this computer)
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import gemini_client as gc  # noqa: E402

shell = (Path(__file__).resolve().parents[1] / 'web' / 'shell.js').read_text(encoding='utf-8')
saved = os.environ.pop('BENCHMATE_OMNIROUTE_TIMEOUT', None)
try:
    # the check: a number of seconds in range, else no setting (the key is left out)
    assert 'omniroute_timeout_s' not in gc.sanitise_settings({})
    assert gc.sanitise_settings({'omniroute_timeout_s': 240})['omniroute_timeout_s'] == 240
    assert gc.sanitise_settings({'omniroute_timeout_s': '180'})['omniroute_timeout_s'] == 180
    for bad in (5, 9, 601, 99999, -1, 'soon', '', None, True, 12.5, [], {}):
        assert 'omniroute_timeout_s' not in gc.sanitise_settings({'omniroute_timeout_s': bad}), bad
    assert gc.sanitise_settings({'omniroute_timeout_s': 10})['omniroute_timeout_s'] == 10
    assert gc.sanitise_settings({'omniroute_timeout_s': 600})['omniroute_timeout_s'] == 600

    # the order of precedence: Settings, then the variable, then 300; the other services keep their 60 s
    gc.set_settings(None)
    assert gc.timeout_for('omniroute') == 300 and gc.timeout_for('gemini') == 60 and gc.timeout_for('groq') == 60
    os.environ['BENCHMATE_OMNIROUTE_TIMEOUT'] = '200'
    assert gc.timeout_for('omniroute') == 200
    gc.set_settings({'omniroute_timeout_s': 450})
    assert gc.timeout_for('omniroute') == 450, 'Settings win over the variable'
    assert gc.timeout_for('gemini') == 60 and gc.timeout_for('groq') == 60
    gc.set_settings({'omniroute_timeout_s': 5})
    assert gc.timeout_for('omniroute') == 200, 'a bad value is no setting: the variable'
    del os.environ['BENCHMATE_OMNIROUTE_TIMEOUT']
    assert gc.timeout_for('omniroute') == 300

    # what the Settings dialog is told: the wait now in force and the default
    gc.set_settings({'omniroute_timeout_s': 240})
    ov = gc.overview()
    assert ov['omniroute_timeout_s'] == 240 and ov['omniroute_timeout_default'] == 300, ov
    gc.set_settings(None)
    assert gc.overview()['omniroute_timeout_s'] == 300
finally:
    gc.set_settings(None)
    if saved is None:
        os.environ.pop('BENCHMATE_OMNIROUTE_TIMEOUT', None)
    else:
        os.environ['BENCHMATE_OMNIROUTE_TIMEOUT'] = saved

# the dialog: a number field in the AI tab's Behaviour section (10-600), sent with the other AI settings; the default is not stored
assert 'id="gmAiTimeout"' in shell and 'min="10" max="600"' in shell
assert "Wait for its answer" in shell
assert shell.count('omniroute_timeout_s') >= 2, 'sent when saving, and when the saved state is compared'
assert "ov.omniroute_timeout_default" in shell and "ov.omniroute_timeout_s" in shell
print('AI timeout setting test passed.')
