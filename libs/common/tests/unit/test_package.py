import re
from importlib.metadata import version

import mytube_common


def test_the_version_comes_from_the_package_metadata():
    assert mytube_common.__version__ == version("mytube-common")


def test_the_version_has_the_form_of_a_release_tag():
    # The release workflow compares it with the tag common-vX.Y.Z.
    assert re.fullmatch(r"\d+\.\d+\.\d+", mytube_common.__version__)
