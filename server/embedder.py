"""
Embedder: client for Ollama nomic-embed-text
Returns 768-dim vectors via Ollama REST API
"""
import json
import urllib.request
import urllib.error


OLLAMA_URL = "http://localhost:11434/api/embed"
MODEL = "nomic-embed-text"


def embed(texts: list[str]) -> list[list[float]]:
    """
    Send list of texts to Ollama, return list of embedding vectors.
    Each vector is 768 floats.
    """
    if not texts:
        return []

    body = json.dumps({
        "model": MODEL,
        "input": texts,
    }).encode("utf-8")

    req = urllib.request.Request(
        OLLAMA_URL,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Ollama HTTP {e.code}: {e.read().decode('utf-8', errors='replace')[:200]}")
    except Exception as e:
        raise RuntimeError(f"Ollama error: {e}")

    embeddings = data.get("embeddings", [])
    return embeddings