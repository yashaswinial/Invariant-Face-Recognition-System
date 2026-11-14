
import cv2
from pathlib import Path


class FaceDetector:
    def __init__(self):
        model_path = (
            Path(__file__).resolve().parent.parent
            / "models"
            / "face_detection_yunet_2023mar.onnx"
        )

        if not model_path.exists():
            raise FileNotFoundError(
                f"YuNet model not found: {model_path}"
            )

        self.detector = cv2.FaceDetectorYN.create(
            str(model_path),
            "",
            (320, 320),
            0.7,   # confidence threshold
            0.3,   # NMS threshold
            5000   # top K candidates
        )

    def detect_faces(self, image):
        if image is None:
            raise ValueError("Image could not be loaded")

        height, width = image.shape[:2]

        # YuNet requires the current image dimensions
        self.detector.setInputSize((width, height))

        _, detections = self.detector.detect(image)

        results = []

        if detections is None:
            return results

        for face in detections:
            x, y, w, h = face[:4]

            results.append({
                "x": int(x),
                "y": int(y),
                "width": int(w),
                "height": int(h),
                "confidence": round(float(face[14]), 4)
            })

        return results
