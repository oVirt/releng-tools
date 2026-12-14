# Copyright the oVirt Authors
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.  See the
# GNU General Public License for more details.
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software
# Foundation, Inc., 675 Mass Ave, Cambridge, MA 02139, USA.

# Adding this file to the repository root puts the root directory on
# sys.path, letting the tests import the top-level modules (github_api).

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
