import requests
from utils import FUSION_API_KEY, FUSION_SECRET_KEY


resp = requests.get(
    "https://api-key.fusionbrain.ai/key/api/v1/pipelines",
    headers={
        "X-Key": f"Key {FUSION_API_KEY}",
        "X-Secret": f"Secret {FUSION_SECRET_KEY}",
    },
)
print(resp.status_code, resp.text)
