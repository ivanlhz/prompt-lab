import { z } from "zod";

/** Proporciones comunes a todos los modelos con proporción. */
const BASE_ASPECT_RATIOS = ["1:1", "16:9", "9:16", "4:3", "3:4"] as const;

/** Proporciones extra que solo admite gemini-nano-banana-3. */
const EXTENDED_ASPECT_RATIOS = ["1:4", "4:1", "1:8", "8:1"] as const;

export const ASPECT_RATIOS = [
  ...BASE_ASPECT_RATIOS,
  ...EXTENDED_ASPECT_RATIOS,
] as const;

export type AspectRatio = (typeof ASPECT_RATIOS)[number];

export type ImageSizeOption = { label: string; value: string };

const DEFAULT_IMAGE_SIZES: ImageSizeOption[] = [
  { label: "1k", value: "1K" },
  { label: "2k", value: "2K" },
  { label: "4k", value: "4K" },
  { label: "8k", value: "8K" },
];

const OPENAI_IMAGE_SIZES: ImageSizeOption[] = [
  { label: "Auto", value: "auto" },
  { label: "1024×1024 (Square)", value: "1024x1024" },
  { label: "1536×1024 (Landscape)", value: "1536x1024" },
  { label: "1024×1536 (Portrait)", value: "1024x1536" },
];

type DefaultImageSizeValue = (typeof DEFAULT_IMAGE_SIZES)[number]["value"];

/** Tamaños que soporta cada modelo. Los modelos no listados usan 1K, 2K y 4K (8K es exclusivo de gemini-nano-banana-3). */
export const MODEL_SUPPORTED_SIZES: Record<string, DefaultImageSizeValue[]> = {
  "gemini-2.5-flash-image": ["1K"],
  "gemini-3-pro-image-preview": ["1K", "2K", "4K"],
  "gemini-3.1-flash-image-preview": ["1K", "2K", "4K"],
  "gemini-nano-banana-3": ["1K", "2K", "4K", "8K"],
};

const DEFAULT_SIZE_VALUES_WITHOUT_8K: DefaultImageSizeValue[] = ["1K", "2K", "4K"];

export function getSizesForModel(model: string) {
  if (model === "gpt-image-1" || model === "gpt-image-2") return OPENAI_IMAGE_SIZES;
  const supported = MODEL_SUPPORTED_SIZES[model] ?? DEFAULT_SIZE_VALUES_WITHOUT_8K;
  return DEFAULT_IMAGE_SIZES.filter((s) => supported.includes(s.value));
}

/** Models that support aspect_ratio. Models not listed do NOT support it. */
const MODELS_WITH_ASPECT_RATIO = new Set([
  "gemini-3-pro-image-preview",
  "gemini-3.1-flash-image-preview",
  "gemini-nano-banana-3",
  "gpt-image-1",
  "gpt-image-2",
]);

export function supportsAspectRatio(model: string): boolean {
  return MODELS_WITH_ASPECT_RATIO.has(model);
}

const NO_ASPECT_RATIOS: readonly AspectRatio[] = [];

/** Proporciones que ofrece cada modelo. Vacío si el modelo no admite proporción. */
export function getAspectRatiosForModel(model: string): readonly AspectRatio[] {
  if (!supportsAspectRatio(model)) return NO_ASPECT_RATIOS;
  if (model === "gemini-nano-banana-3") return ASPECT_RATIOS;
  return BASE_ASPECT_RATIOS;
}

export const MAX_IMAGES_PER_PROMPT = 4;

export const trialFormSchema = z.object({
  provider: z.string().min(1, "Provider is required"),
  model: z.string().min(1, "Model is required"),
  temperature: z.number().min(0, "Min 0").max(2, "Max 2"),
  aspectRatio: z.enum(ASPECT_RATIOS).optional(),
  imageSize: z.string().optional(),
  prompts: z
    .array(z.string().min(1, "Prompt cannot be empty"))
    .min(1, "At least one prompt is required"),
  imagesPerPrompt: z.number().int().min(1).max(MAX_IMAGES_PER_PROMPT),
});

export type TrialFormData = z.infer<typeof trialFormSchema>;
