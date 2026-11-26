import { Upload } from "lucide-react";
import { useRef, useState, type ChangeEvent } from "react";
import { useNavigate } from "react-router";
import { useUploadLecture } from "../../services/lectures";
import { ApiError } from "../../services/api";
import { Button } from "../ui/Button";
import { Spinner } from "../ui/Spinner";

const MAX_BYTES = 25 * 1024 * 1024;

const REUSED_NOTICE = "You'd already uploaded this PDF, so here's the existing lecture.";

function precheck(file: File): string | null {
  const isPdf = file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf");
  if (!isPdf) return "Choose a PDF file.";
  if (file.size > MAX_BYTES) return "PDFs can be at most 25 MB.";
  return null;
}

export function UploadButton({ subjectId }: { subjectId: number }) {
  const input = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();
  const upload = useUploadLecture(subjectId);
  const [localError, setLocalError] = useState<string | null>(null);

  function handleChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    upload.reset();
    const problem = precheck(file);
    setLocalError(problem);
    if (problem) return;
    upload.mutate(file, {
      onSuccess: (lecture) => {
        if (lecture.reused) {
          navigate(`/library/lectures/${lecture.id}`, { state: { notice: REUSED_NOTICE } });
        }
      },
    });
  }

  const serverError =
    upload.error instanceof ApiError
      ? upload.error.message
      : upload.error
        ? "Something went wrong. Try again."
        : null;
  const message = localError ?? serverError;

  return (
    <div className="flex flex-col items-end gap-1.5">
      <div className="flex items-center gap-3">
        {upload.isPending ? <Spinner label="Uploading…" /> : null}
        <Button variant="primary" disabled={upload.isPending} onClick={() => input.current?.click()}>
          <Upload aria-hidden className="size-4" />
          Upload PDF
        </Button>
      </div>
      <input
        ref={input}
        type="file"
        accept="application/pdf,.pdf"
        hidden
        aria-hidden
        tabIndex={-1}
        onChange={handleChange}
      />
      {message ? (
        <p role="alert" className="max-w-sm text-right text-sm text-danger">
          {message}
        </p>
      ) : null}
    </div>
  );
}
