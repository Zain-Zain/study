import threading

# pdfium isn't thread safe even across different documents (see pypdfium2 docs)
# so every pdfium call holds this lock
PDFIUM_LOCK = threading.Lock()
