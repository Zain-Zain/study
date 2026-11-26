import threading

# PDFium is not thread-safe, even across separate documents (pypdfium2 docs, "Incompatibility
# with Threading"). Every pdfium call in the app, from any thread, holds this lock.
PDFIUM_LOCK = threading.Lock()
