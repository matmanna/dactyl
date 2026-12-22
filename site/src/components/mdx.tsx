import defaultMdxComponents from 'fumadocs-ui/mdx';
import { Tab, Tabs } from 'fumadocs-ui/components/tabs';
import type { MDXComponents } from 'mdx/types';
import { ArchitectureDiagram, Key, ResumeDiagram, SetupsDiagram, SurvivalDiagram } from './diagrams';
import { Hero, S, Unverified } from './bits';

export function getMDXComponents(components?: MDXComponents) {
  return {
    ...defaultMdxComponents,
    ArchitectureDiagram,
    SurvivalDiagram,
    SetupsDiagram,
    ResumeDiagram,
    Key,
    Hero,
    S,
    Unverified,
    Tab,
    Tabs,
    ...components,
  } satisfies MDXComponents;
}

export const useMDXComponents = getMDXComponents;

declare global {
  type MDXProvidedComponents = ReturnType<typeof getMDXComponents>;
}
