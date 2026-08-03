"use client";

import { AppHeader } from "@/components/core/app-header";
import { ContentWrapper } from "@/components/core/content-wrapper";
import { FeaturesHeader } from "./header";

export default function ProjectFeaturesLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <AppHeader header={<FeaturesHeader />} />
      <ContentWrapper>{children}</ContentWrapper>
    </>
  );
}
