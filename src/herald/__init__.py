"""Herald: AI-curated daily briefing."""

import warnings

# trafilatura's dependency chain imports urllib3's optional SOCKS module at import time
warnings.filterwarnings("ignore", message="SOCKS support in urllib3")

__version__ = "0.3.10b0"
