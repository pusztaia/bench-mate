"""The owner's own rating of a coffee (my_rating 1-10) and the optional taste aspects (my_aspects, 1-10 each): kept by the
library, cleaned on the way in, never changed by a re-read. Nothing leaves this computer."""
import testmode  # noqa: F401  (first: no connection off this computer)
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import bean_ai  # noqa: E402
import bean_import  # noqa: E402

assert bean_import.ASPECTS == ('acidity', 'body', 'sweetness', 'bitterness', 'aftertaste', 'balance')
empty = bean_import.empty_bean()
assert empty['my_rating'] is None and empty['my_aspects'] == {k: None for k in bean_import.ASPECTS}


def clean(**kw):
    return bean_import.sanitise_bean({'name': 'Huila', **kw})


assert clean()['my_rating'] is None, 'an old record has none'
assert clean(my_rating=8)['my_rating'] == 8
assert clean(my_rating=8.0)['my_rating'] == 8, 'a whole float is fine'
assert clean(my_dose_g=17.5)['my_dose_g'] == 17.5 and clean(my_dose_g=90)['my_dose_g'] is None, 'the own dose, 1-40 g'
for bad in (0, 11, -1, 7.5, '8', True, None, [], {}):
    assert clean(my_rating=bad)['my_rating'] is None, bad
a = clean(my_aspects={'acidity': 9, 'body': 11, 'sweetness': '5', 'bitterness': 3.0, 'nonsense': 4, 'balance': True})['my_aspects']
assert a == {'acidity': 9, 'body': None, 'sweetness': None, 'bitterness': 3, 'aftertaste': None, 'balance': None}, a
assert clean(my_aspects='high')['my_aspects'] == {k: None for k in bean_import.ASPECTS}
assert clean(my_aspects={'acidity': 4})['my_rating'] is None, 'aspects without an overall rating are kept'
assert clean(my_aspects={'acidity': 4})['my_aspects']['acidity'] == 4

with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    saved = bean_import.save_bean(d, {'name': 'Huila', 'my_rating': 9, 'my_aspects': {'body': 7}})
    again = bean_import.load_bean(d, saved['id'])
    assert again['my_rating'] == 9 and again['my_aspects']['body'] == 7
    # an import from a JSON file keeps them too
    out = bean_import.import_beans(d, [{'name': 'Other', 'my_rating': 4}])
    rows = [b for b in bean_import.list_beans(d) if b['name'] == 'Other']
    assert rows and rows[0]['my_rating'] == 4, out

# a re-read sends only the roaster's details: the owner's marks are not among them (and so are never changed by it)
assert 'my_rating' not in bean_ai.SAVED_KEYS and 'my_aspects' not in bean_ai.SAVED_KEYS
print('bean rating ok')
