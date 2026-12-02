import "@testing-library/jest-dom/vitest";

import { cleanup, configure } from "@testing-library/react";
import { afterEach } from "vitest";

// A screen's first paint can take over a second when the test files run in parallel; the 1 s default makes
// findBy* fail for slowness, not for a real fault. A passing test is not slowed by a longer wait.
configure({ asyncUtilTimeout: 5000 });

// jsdom has no scrolling; the router calls window.scrollTo on navigation.
window.scrollTo = () => {};

// Vitest globals are off, so Testing Library's automatic cleanup isn't registered; do it here.
afterEach(() => {
  cleanup();
});
