// The words of the landing page. A test keeps numbers, quotes and promises the system cannot keep out of them.
import type { StockStatus } from "./shelf-now";

export const LANDING: {
  title: string;
  lead: string;
  states: { status: StockStatus; text: string }[];
  after: string;
  steps: { title: string; text: string }[];
  privacyTitle: string;
  privacy: string;
} = {
  title: "What is on the shelf, and what has run out",
  lead: "Project A reads a shop's shelf through a camera, so you can check the stock from anywhere. It is a pilot.",
  states: [
    { status: "IN_STOCK", text: "There are units on the shelf." },
    { status: "LOW", text: "Almost gone." },
    { status: "OOS", text: "None left." },
    { status: "NOT_IN_VIEW", text: "The camera cannot see that place, so we do not guess." },
  ],
  after: "You also see when a product ran out and when it came back, with a photo of the shelf.",
  steps: [
    { title: "A camera looks at the shelf", text: "Every few minutes while the shop is open." },
    { title: "Software counts the products", text: "It names each product and counts its units." },
    { title: "You read the result here", text: "With the time of the last reading." },
  ],
  privacyTitle: "People in the picture",
  privacy:
    "Before a picture is stored, software blurs the faces and heads it finds. It can still miss someone, so pictures stay private: only the team and approved accounts can open them. No video is recorded. Blurred pictures are kept to check and improve the counting.",
};
