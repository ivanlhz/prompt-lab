import { z } from "zod";

export const ASPECT_RATIOS = ["1:1", "16:9", "9:16", "4:3", "3:4", "4:5"] as const;

export type ImageSizeOption = { label: string; value: string };

const DEFAULT_IMAGE_SIZES: ImageSizeOption[] = [
  { label: "1k", value: "1K" },
  { label: "2k", value: "2K" },
  { label: "4k", value: "4K" },
];

const OPENAI_IMAGE_SIZES: ImageSizeOption[] = [
  { label: "Auto", value: "auto" },
  { label: "1024×1024 (Square)", value: "1024x1024" },
  { label: "1536×1024 (Landscape)", value: "1536x1024" },
  { label: "1024×1536 (Portrait)", value: "1024x1536" },
];

/** gpt-image-2 admite resoluciones arbitrarias, no solo las tres estandar. */
const GPT_IMAGE_2_SIZES: ImageSizeOption[] = [
  ...OPENAI_IMAGE_SIZES,
  { label: "2048×2560 (4:5)", value: "2048x2560" },
];

type DefaultImageSizeValue = (typeof DEFAULT_IMAGE_SIZES)[number]["value"];

/** Which image sizes each model supports. Models not listed default to all sizes. */
export const MODEL_SUPPORTED_SIZES: Record<string, DefaultImageSizeValue[]> = {
  "gemini-2.5-flash-image": ["1K"],
  "gemini-3-pro-image-preview": ["1K", "2K", "4K"],
  "gemini-3.1-flash-image-preview": ["1K", "2K", "4K"],
  "gemini-3-pro-image": ["1K", "2K", "4K"],
  "gemini-nano-banana-2.1": ["1K", "2K", "4K"],
};

export function getSizesForModel(model: string) {
  if (model === "gpt-image-2") return GPT_IMAGE_2_SIZES;
  if (model === "gpt-image-1") return OPENAI_IMAGE_SIZES;
  const supported = MODEL_SUPPORTED_SIZES[model];
  if (!supported) return DEFAULT_IMAGE_SIZES;
  return DEFAULT_IMAGE_SIZES.filter((s) => supported.includes(s.value));
}

type AspectRatio = (typeof ASPECT_RATIOS)[number];

/**
 * Which aspect ratios each model supports. Models not listed do NOT support
 * aspect_ratio at all. gpt-image-1 solo tiene medidas estandar, asi que no
 * puede materializar 4:5; gpt-image-2 la resuelve como 2048x2560.
 */
const MODEL_SUPPORTED_ASPECT_RATIOS: Record<string, readonly AspectRatio[]> = {
  "gemini-3-pro-image-preview": ASPECT_RATIOS,
  "gemini-3.1-flash-image-preview": ASPECT_RATIOS,
  "gemini-3-pro-image": ASPECT_RATIOS,
  "gemini-nano-banana-2.1": ASPECT_RATIOS,
  "gpt-image-1": ["1:1", "16:9", "9:16", "4:3", "3:4"],
  "gpt-image-2": ASPECT_RATIOS,
};

export function getAspectRatiosForModel(model: string): readonly AspectRatio[] {
  return MODEL_SUPPORTED_ASPECT_RATIOS[model] ?? [];
}

export function supportsAspectRatio(model: string): boolean {
  return getAspectRatiosForModel(model).length > 0;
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
