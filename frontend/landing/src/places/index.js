// The places in the order of the page. Only the first is there from the start; the code of the others is a chunk of its own each, fetched in a quiet moment or at once when somebody goes there,
// so nothing of it weighs on the first screen. section: where it stands on the page. The door is not on the way of the scroll: route.js opens it.
import { Shelf } from "./shelf.js";
export const PLACES = [
  { id: "shelf", place: Shelf },
  { id: "how", section: ".how", load: () => import("./how.js") },
  { id: "people", section: ".people", load: () => import("./people.js") },
  { id: "closing", section: ".closing", load: () => import("./closing.js") },
  { id: "door", load: () => import("./door.js") },
];
