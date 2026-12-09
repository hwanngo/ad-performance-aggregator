"""Run the ad performance aggregator: python aggregator.py --input ad_data.csv --output results/"""

import sys

from ad_aggregator.cli import main

if __name__ == "__main__":
    sys.exit(main())
