"""Diagnose -> Backflush guide. The four values (pressurize s, depressurize s, cycles, temperature) are saved in
data/backflush-profile.json (GET/POST /api/backflush/guide, nothing sent); POST /api/machine/backflush/profile ->
install_backflush_profile writes the profile built from them over the built-in 'flush' (req:profiles:save, id
'flush', utility), never a profile from a request; refused while something runs. Offline: a fake link, temp data."""
import testmode  # noqa: F401  (first: no connection off this computer)
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import machine_control
import server


class FakeLink:
    def __init__(self, running=False, has_flush=True, connected=True):
        self.status = {'process': {'a': 1, 'l': 'Bloom'} if running else None, 'sys': {'s': 'ready'}}
        self.connected = connected
        self.has_flush = has_flush
        self.requests = []

    def live_status(self, sample_seconds=0.3, timeout=3):
        return {'connected': self.connected, 'status': self.status}

    def request(self, message, response_tp, timeout=8):
        self.requests.append(message)
        if message['tp'] == 'req:profiles:list':
            rows = [{'id': 'p9bar', 'label': '9 Bar', 'selected': True}]
            if self.has_flush:
                rows.append({'id': 'flush', 'label': '[Utility] Backflush'})
            return {'tp': response_tp, 'profiles': rows}
        if message['tp'] == 'req:profiles:save':
            return {'tp': response_tp, 'profile': dict(message['profile'])}
        raise AssertionError(message)


def refused(fn, err=ValueError):
    try:
        fn()
    except err:
        return True
    raise AssertionError('should have been refused')


# the default: 5 x (5 s Pressurize, pump 100 %, valve closed + 10 s Depressurize, pump off, valve open), 75 s, 93 C
default = server.build_backflush_profile(machine_control.BACKFLUSH_GUIDE_DEFAULTS)
assert default['label'] == '[Utility] Backflush' and default['type'] == 'standard' and default['utility'] is True and default['temperature'] == 93
assert len(default['phases']) == 10 and sum(p['duration'] for p in default['phases']) == 75
assert [(p['name'], p['pump'], p['valve'], p['duration']) for p in default['phases'][:2]] == [('Pressurize', 100, 1, 5), ('Depressurize', 0, 0, 10)]

# the values: saved here, checked against the limits, Reset goes back to the defaults
with tempfile.TemporaryDirectory() as td:
    g = server.backflush_guide(td)
    assert g['params'] == machine_control.BACKFLUSH_GUIDE_DEFAULTS and g['is_default'] and g['profile'] == default, g
    saved = server.save_backflush_params(td, {'pressurize_s': 10, 'depressurize_s': 10, 'cycles': 5.0, 'temperature': 92.5})
    assert saved == {'pressurize_s': 10, 'depressurize_s': 10, 'cycles': 5, 'temperature': 92.5}, saved
    assert json.loads((Path(td) / 'backflush-profile.json').read_text(encoding='utf-8')) == saved
    g = server.backflush_guide(td)
    assert not g['is_default'] and sum(p['duration'] for p in g['profile']['phases']) == 100 and g['profile']['temperature'] == 92.5
    for bad in ({**saved, 'cycles': 0}, {**saved, 'cycles': 2.5}, {**saved, 'pressurize_s': 31}, {**saved, 'depressurize_s': '10'},
                {**saved, 'temperature': 120}, {**saved, 'temperature': True}, {'cycles': 5}, []):
        refused(lambda: server.save_backflush_params(td, bad))
    assert server.load_backflush_params(td) == saved  # a refused save leaves the saved values alone
    (Path(td) / 'backflush-profile.json').write_text('{broken', encoding='utf-8')
    assert server.load_backflush_params(td) == machine_control.BACKFLUSH_GUIDE_DEFAULTS  # unreadable: the defaults
    server.save_backflush_params(td, saved)
    assert server.save_backflush_params(td, None) == machine_control.BACKFLUSH_GUIDE_DEFAULTS and not (Path(td) / 'backflush-profile.json').exists()

# written over the built-in one: id 'flush', utility, exactly the built profile; the list is read first
link = FakeLink()
edited = server.build_backflush_profile({'pressurize_s': 10, 'depressurize_s': 10, 'cycles': 4, 'temperature': 93})
r = server.install_backflush_profile(link, edited)
assert r == {'ok': True, 'id': 'flush', 'label': '[Utility] Backflush', 'replaced': '[Utility] Backflush'}, r
assert [m['tp'] for m in link.requests] == ['req:profiles:list', 'req:profiles:save'], link.requests
sent = link.requests[1]['profile']
assert sent['id'] == 'flush' and sent['utility'] is True and sent['phases'] == edited['phases'] and len(sent['phases']) == 8, sent
assert 'selected' not in sent and 'favorite' not in sent

# a machine without the built-in one gets it created under that id
link = FakeLink(has_flush=False)
assert server.install_backflush_profile(link, default)['replaced'] is None
assert link.requests[-1]['profile']['id'] == 'flush'

# refused while something runs, without a live status, or for an invalid profile: nothing is written
for bad, err, prof in ((FakeLink(running=True), server.MachineBusy, default), (FakeLink(connected=False), RuntimeError, default),
                       (FakeLink(), ValueError, {**default, 'phases': []})):
    refused(lambda: server.install_backflush_profile(bad, prof), err)
    assert not any(m['tp'] == 'req:profiles:save' for m in bad.requests), bad.requests

# the routes: the write takes no profile from the body; the guide's values are data only;
# the generator still may not edit the system profiles
route = lambda routes, path: server.Handler._route(routes, path)[0].__name__
assert route(server.Handler.POST_ROUTES, '/api/machine/backflush/profile') == 'post_backflush_profile'
assert route(server.Handler.POST_ROUTES, '/api/machine/backflush') == 'post_machine_backflush'
assert route(server.Handler.POST_ROUTES, '/api/backflush/guide') == 'post_backflush_guide'
assert route(server.Handler.GET_ROUTES, '/api/backflush/guide') == 'get_backflush_guide'
refused(lambda: server.send_profile_to_machine('127.0.0.1:1', default, edit_id='flush'))

print('Backflush profile test passed.')
