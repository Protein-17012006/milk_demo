"use client";

// The groups the lost units fall into, most lost first, each with a photo and "See the places" (3.3).

import React from "react";
import { Button } from "@/components/ui/Button";
import type { ApiModelPage } from "@/lib/api-types";
import { useOpenPhotos } from "./photos-context";

export function LostGroups({ page }: { page: ApiModelPage }) {
  const open = useOpenPhotos();
  if (!page.groups?.length) return null;
  return (
    <ul className="mt-4 flex flex-wrap gap-4">
      {page.groups.map((group) => (
        <li key={group.key} data-model-group={group.key} className="text-body">
          {group.lost} of {group.of}
          <Button kind="words" data-model-see onClick={() => open({ group: group.key, kind: "lost" })}>
            See the {group.places} places
          </Button>
        </li>
      ))}
    </ul>
  );
}
