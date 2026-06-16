---
name: Institutional Clarity
colors:
  surface: '#f8f9ff'
  surface-dim: '#cbdbf5'
  surface-bright: '#f8f9ff'
  surface-container-lowest: '#ffffff'
  surface-container-low: '#eff4ff'
  surface-container: '#e5eeff'
  surface-container-high: '#dce9ff'
  surface-container-highest: '#d3e4fe'
  on-surface: '#0b1c30'
  on-surface-variant: '#44474d'
  inverse-surface: '#213145'
  inverse-on-surface: '#eaf1ff'
  outline: '#75777e'
  outline-variant: '#c4c6ce'
  surface-tint: '#4d5f7d'
  primary: '#000615'
  on-primary: '#ffffff'
  primary-container: '#0b1f3a'
  on-primary-container: '#7587a7'
  inverse-primary: '#b5c7ea'
  secondary: '#bb0013'
  on-secondary: '#ffffff'
  secondary-container: '#e71520'
  on-secondary-container: '#fffbff'
  tertiary: '#040608'
  on-tertiary: '#ffffff'
  tertiary-container: '#1c1f21'
  on-tertiary-container: '#848789'
  error: '#ba1a1a'
  on-error: '#ffffff'
  error-container: '#ffdad6'
  on-error-container: '#93000a'
  primary-fixed: '#d6e3ff'
  primary-fixed-dim: '#b5c7ea'
  on-primary-fixed: '#071c36'
  on-primary-fixed-variant: '#364764'
  secondary-fixed: '#ffdad6'
  secondary-fixed-dim: '#ffb4ab'
  on-secondary-fixed: '#410002'
  on-secondary-fixed-variant: '#93000d'
  tertiary-fixed: '#e0e3e6'
  tertiary-fixed-dim: '#c4c7ca'
  on-tertiary-fixed: '#191c1e'
  on-tertiary-fixed-variant: '#44474a'
  background: '#f8f9ff'
  on-background: '#0b1c30'
  surface-variant: '#d3e4fe'
typography:
  display-lg:
    fontFamily: Inter
    fontSize: 32px
    fontWeight: '700'
    lineHeight: 40px
    letterSpacing: -0.02em
  display-lg-mobile:
    fontFamily: Inter
    fontSize: 24px
    fontWeight: '700'
    lineHeight: 32px
    letterSpacing: -0.01em
  headline-md:
    fontFamily: Inter
    fontSize: 20px
    fontWeight: '600'
    lineHeight: 28px
    letterSpacing: -0.01em
  body-lg:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: '400'
    lineHeight: 26px
  body-sm:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: '400'
    lineHeight: 20px
  label-caps:
    fontFamily: Inter
    fontSize: 12px
    fontWeight: '600'
    lineHeight: 16px
    letterSpacing: 0.05em
  mono-code:
    fontFamily: jetbrainsMono
    fontSize: 13px
    fontWeight: '400'
    lineHeight: 20px
rounded:
  sm: 0.25rem
  DEFAULT: 0.5rem
  md: 0.75rem
  lg: 1rem
  xl: 1.5rem
  full: 9999px
spacing:
  max-width: 900px
  section-gap: 3rem
  element-gap: 1rem
  container-padding: 2rem
  mobile-margin: 1rem
---

## Brand & Style
The design system is engineered to evoke trust, precision, and institutional stability. It departs from the "experimental AI" aesthetic characterized by vibrant gradients and neon glows, opting instead for a **Corporate / Modern** style inspired by premium financial documentation.

The target audience consists of investors seeking reliable information. The UI must feel like an extension of a high-end financial help desk: calm, authoritative, and efficient. This is achieved through a restricted color palette, generous negative space, and a focus on typographic hierarchy rather than decorative elements. The emotional response should be one of "effortless credibility."

## Colors
The palette is rooted in financial tradition but executed with modern lightness.
- **Primary (#0B1F3A):** Deep Navy used for core brand identity, primary headings, and high-emphasis text. It provides the visual "weight" required for a credible fintech product.
- **Brand Accent (#ED1C24):** A vibrant red reserved for strategic highlights, small brand markers, and critical calls to action. Use sparingly to maintain a calm environment.
- **Surface (#F5F7FA):** A cool blue-gray foundation that reduces eye strain and provides a clean backdrop for white content cards.
- **Compliance/Warning (#B45309):** An amber tone specifically for regulatory disclaimers and risk notes, ensuring high visibility without inducing panic.

## Typography
The typography utilizes **Inter** to achieve a systematic, utilitarian feel that remains highly readable at all scales. 
- **Headlines:** Use a slightly tighter letter-spacing and heavier weights to anchor sections.
- **Body:** Line heights are set at 1.6x for the primary body text to facilitate long-form reading of complex financial FAQs.
- **Labels:** Small caps are used for section metadata and compliance markers to differentiate them from the main narrative flow.
- **Accessibility:** Ensure a minimum contrast ratio of 4.5:1 for all body text against surface colors.

## Layout & Spacing
This design system employs a **Fixed Grid** philosophy for the core reading experience, centering content within a 900px container to optimize line length and focus.

- **Desktop:** 900px centered max-width. Elements follow a vertical rhythm based on an 8px baseline. 
- **Tablet/Mobile:** The layout transitions to a fluid model with 24px (tablet) or 16px (mobile) horizontal margins. 
- **Whitespace:** Use generous top/bottom padding (48px to 64px) between major FAQ sections to prevent cognitive overload.

## Elevation & Depth
Depth is signaled through **Tonal Layers** and **Ambient Shadows** rather than stark borders.

- **Level 0 (Background):** The blue-gray surface (#F5F7FA).
- **Level 1 (Cards):** Pure white (#FFFFFF) surfaces with a subtle, highly-diffused shadow (0px 4px 20px rgba(11, 31, 58, 0.04)).
- **Level 2 (Interactive/Floating):** Increased shadow spread (0px 8px 30px rgba(11, 31, 58, 0.08)) to indicate hover states or active dropdowns.
- **Focus States:** Use a 2px offset ring in the primary navy color to ensure keyboard accessibility.

## Shapes
The shape language is "Rounded," striking a balance between modern friendliness and professional structure. 

- **Containers & Cards:** 12px or 16px corner radius.
- **Inputs & Buttons:** 8px corner radius for a more precise, functional appearance.
- **Checkboxes:** 4px radius, avoiding fully square corners to maintain the system's softness.

## Components
- **Buttons:** Primary buttons use the Navy background with White text. Secondary buttons use a Navy outline with a transparent background. No gradients.
- **Cards:** White background, 16px radius, subtle elevation. Used for individual FAQ answers and search results.
- **Input Fields:** Soft gray borders (1px solid #E2E8F0) that thicken to 2px Navy on focus. 
- **Compliance Banner:** An amber-tinted box (#FFFBEB) with a left-accent border (4px solid #B45309). Use the `body-sm` or `label-caps` typography for legal text.
- **Chips/Tags:** Used for "Tax," "SIP," or "Withdrawal" categories. Use a light version of the primary color (#E1E7EF) with Navy text, 100px radius.
- **Lists:** Unordered lists should use the Brand Red (#ED1C24) for custom bullet points to maintain brand presence in text-heavy areas.