import sys

if __name__ == '__main__' and sys.argv[1:2] == ['--make-tiles']:
    # A packaged Apps runs itself again to cut up very large images. See exhibitera/apps/features/tiles.py
    from exhibitera.apps.features import tile_maker
    sys.exit(tile_maker.main(sys.argv[2:]))

import exhibitera.common.config as ex_config

# Must be set before importing Apps, as its modules resolve user file paths at import time
ex_config.user_data_folder_name = "Exhibitera Apps"

from exhibitera.apps import Apps

if __name__ == '__main__':
    Apps.run()
