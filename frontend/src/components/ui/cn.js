// Minimal class joiner: variants are prop-driven so there are no conflicting
// utilities to merge — callers only append additive classes.
export const cn = (...parts) => parts.flat().filter(Boolean).join(' ');
