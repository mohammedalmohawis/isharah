import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / '.env')
os.environ.setdefault('USE_CPU', '1')
os.environ.setdefault('LOCAL_DEV', '1')

import uvicorn

if __name__ == '__main__':
    uvicorn.run('api.main:app', host='127.0.0.1', port=int(os.environ.get('PORT', '8000')), ws_max_size=2 * 1024 * 1024)
