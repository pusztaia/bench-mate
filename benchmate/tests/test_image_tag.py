"""common.image_tag: the stack's BENCHMATE_VERSION; a stack that follows the `latest` tag reports the app's own version."""
import testmode  # noqa: F401
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'backend'))
from common import APP_VERSION, image_tag

for given, want in ((None, None), ('', None), ('1.6.2', '1.6.2'), ('latest', APP_VERSION)):
    if given is None:
        os.environ.pop('BENCHMATE_VERSION', None)
    else:
        os.environ['BENCHMATE_VERSION'] = given
    assert image_tag() == want, (given, image_tag(), want)
print('image_tag ok')
