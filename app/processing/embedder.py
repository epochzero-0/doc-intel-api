from app.openai_client import embed

def chunk_text(text: str, chunk_size: int = 800, overlap: int = 100):
    """
    Splits text into chunks with overlap so context isn't lost mid-sentence.
    """
    chunks = []
    for i in range(0, len(text), chunk_size - overlap):
        chunks.append(text[i : i + chunk_size])
    return chunks

def get_embedding(text: str):
    """
    Calls OpenAI to turn a string into a 1536-dimensional vector.
    """
    # replace newlines which can sometimes mess with embeddings
    text = text.replace("\n", " ")

    return embed([text])[0]
