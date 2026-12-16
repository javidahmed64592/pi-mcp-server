import { Alert } from "@mui/material";

export default function ErrorAlert({ message }: { message: string }) {
  return (
    <Alert
      severity="error"
      sx={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}
    >
      {message}
    </Alert>
  );
}
