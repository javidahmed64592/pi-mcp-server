import { createTheme } from "@mui/material/styles";

export const MONOSPACE =
  'ui-monospace, "Cascadia Code", "SF Mono", Menlo, Consolas, monospace';

// Matches the rocket-auth-server login page
const theme = createTheme({
  palette: {
    mode: "dark",
    background: {
      default: "#1a1a1a",
      paper: "#282a28",
    },
    primary: {
      main: "#00a80e",
      light: "#57BB53",
    },
    error: {
      main: "#ff5277",
    },
    text: {
      primary: "#d7efd5",
      secondary: "#9dbb9b",
    },
    divider: "#3a3d3a",
  },
  shape: {
    borderRadius: 10,
  },
  typography: {
    // System fonts, because the Content Security Policy blocks font hosts
    fontFamily: 'system-ui, "Segoe UI", Roboto, sans-serif',
    button: {
      textTransform: "none",
      fontWeight: 600,
    },
  },
  components: {
    MuiOutlinedInput: {
      styleOverrides: {
        root: {
          backgroundColor: "#1a1a1a",
        },
      },
    },
    MuiPaper: {
      styleOverrides: {
        root: {
          backgroundImage: "none",
        },
      },
    },
  },
});

export default theme;
