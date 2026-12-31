import { configure } from "@testing-library/react";

// Whole-suite runs load every worker: the default one second is too short for a first render there.
configure({ asyncUtilTimeout: 5000 });
