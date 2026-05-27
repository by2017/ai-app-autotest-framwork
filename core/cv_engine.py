"""OpenCV本地视觉引擎 - 快速、零成本的元素定位和图像分析

核心能力:
1. 模板匹配 - 在截图中找到参考图片
2. 特征匹配 - SIFT/ORB，抗缩放旋转
3. 颜色定位 - 按颜色区域查找按钮等
4. 轮廓检测 - 识别按钮/输入框等UI形状
5. 图像对比 - 检测页面变化
6. 文字区域检测 - 不依赖OCR的文字区域发现
"""

import time
from dataclasses import dataclass
from typing import Optional
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from loguru import logger


# ─── 数据结构 ──────────────────────────────────────────────────

@dataclass
class CVMatch:
    """OpenCV匹配结果"""
    x: int               # 中心点x
    y: int               # 中心点y
    confidence: float    # 置信度 0~1
    bbox: tuple = None   # (x1, y1, x2, y2) 边界框
    method: str = ""     # 匹配方法

    @property
    def center(self) -> tuple[int, int]:
        return (self.x, self.y)


@dataclass
class CVRegion:
    """OpenCV检测到的区域"""
    x: int
    y: int
    w: int
    h: int
    area: int = 0
    region_type: str = ""   # button / input / text / shape
    color: tuple = None     # 主色调 (BGR)

    @property
    def center(self) -> tuple[int, int]:
        return (self.x + self.w // 2, self.y + self.h // 2)

    @property
    def bbox(self) -> tuple[int, int, int, int]:
        return (self.x, self.y, self.x + self.w, self.y + self.h)


# ─── OpenCV引擎 ────────────────────────────────────────────────

class CVEngine:
    """OpenCV本地视觉引擎"""

    def __init__(self, confidence_threshold: float = 0.8):
        self.confidence_threshold = confidence_threshold
        self._templates_cache: dict[str, np.ndarray] = {}

    # ─── 模板匹配 (Template Matching) ─────────────────────────────

    def find_template(
        self,
        screenshot,
        template,
        confidence: float = None,
        method: int = cv2.TM_CCOEFF_NORMED,
        multi_scale: bool = False,
    ) -> Optional[CVMatch]:
        """
        在截图中查找模板图片

        Args:
            screenshot: 截图 (PIL/numpy/path)
            template: 模板 (PIL/numpy/path)
            confidence: 置信度阈值
            method: 匹配方法
            multi_scale: 多尺度匹配 (抗缩放)

        Returns:
            CVMatch或None
        """
        img = self._to_cv(screenshot)
        tpl = self._to_cv(template)
        threshold = confidence or self.confidence_threshold

        # 转灰度
        img_gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if len(img.shape) == 3 else img
        tpl_gray = cv2.cvtColor(tpl, cv2.COLOR_BGR2GRAY) if len(tpl.shape) == 3 else tpl

        best_match = None
        best_val = 0

        if multi_scale:
            # 多尺度匹配: 在多个缩放比例下尝试
            for scale in [0.8, 0.9, 1.0, 1.1, 1.2, 1.3]:
                h, w = tpl_gray.shape
                new_w, new_h = int(w * scale), int(h * scale)
                if new_w <= 0 or new_h <= 0:
                    continue
                scaled = cv2.resize(tpl_gray, (new_w, new_h))

                if new_h > img_gray.shape[0] or new_w > img_gray.shape[1]:
                    continue

                result = cv2.matchTemplate(img_gray, scaled, method)
                _, max_val, _, max_loc = cv2.minMaxLoc(result)

                if max_val > best_val:
                    best_val = max_val
                    best_match = (max_loc, new_w, new_h, max_val)
        else:
            # 单尺度匹配
            if tpl_gray.shape[0] > img_gray.shape[0] or tpl_gray.shape[1] > img_gray.shape[1]:
                logger.warning("模板尺寸大于截图")
                return None

            result = cv2.matchTemplate(img_gray, tpl_gray, method)
            _, max_val, _, max_loc = cv2.minMaxLoc(result)
            h, w = tpl_gray.shape
            best_match = (max_loc, w, h, max_val)
            best_val = max_val

        if best_match and best_val >= threshold:
            loc, w, h, val = best_match
            return CVMatch(
                x=loc[0] + w // 2,
                y=loc[1] + h // 2,
                confidence=round(float(val), 3),
                bbox=(loc[0], loc[1], loc[0] + w, loc[1] + h),
                method="template" + ("_multi_scale" if multi_scale else ""),
            )

        logger.debug(f"模板匹配未命中 (best={best_val:.3f} < {threshold})")
        return None

    def find_all_templates(
        self,
        screenshot,
        template,
        confidence: float = None,
        min_distance: int = 50,
    ) -> list[CVMatch]:
        """查找所有匹配位置 (非极大值抑制去重)"""
        img = self._to_cv(screenshot)
        tpl = self._to_cv(template)
        threshold = confidence or self.confidence_threshold

        img_gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if len(img.shape) == 3 else img
        tpl_gray = cv2.cvtColor(tpl, cv2.COLOR_BGR2GRAY) if len(tpl.shape) == 3 else tpl

        h, w = tpl_gray.shape
        result = cv2.matchTemplate(img_gray, tpl_gray, cv2.TM_CCOEFF_NORMED)
        locations = np.where(result >= threshold)

        matches = []
        for pt_y, pt_x in zip(*locations):
            conf = float(result[pt_y, pt_x])
            cx, cy = pt_x + w // 2, pt_y + h // 2

            # 非极大值抑制: 和已有匹配保持最小距离
            too_close = False
            for m in matches:
                if abs(m.x - cx) < min_distance and abs(m.y - cy) < min_distance:
                    if conf > m.confidence:
                        m.x, m.y, m.confidence = cx, cy, conf
                    too_close = True
                    break
            if not too_close:
                matches.append(CVMatch(
                    x=cx, y=cy,
                    confidence=round(conf, 3),
                    bbox=(pt_x, pt_y, pt_x + w, pt_y + h),
                    method="template_multi",
                ))

        return sorted(matches, key=lambda m: m.confidence, reverse=True)

    # ─── 特征匹配 (Feature Matching) ──────────────────────────────

    def find_by_features(
        self,
        screenshot,
        template,
        min_matches: int = 10,
        method: str = "orb",
    ) -> Optional[CVMatch]:
        """
        特征点匹配 - 抗旋转、缩放、透视变换

        Args:
            screenshot: 截图
            template: 模板
            min_matches: 最少匹配点数
            method: orb(快速) / sift(精确)
        """
        img = self._to_cv(screenshot)
        tpl = self._to_cv(template)

        img_gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if len(img.shape) == 3 else img
        tpl_gray = cv2.cvtColor(tpl, cv2.COLOR_BGR2GRAY) if len(tpl.shape) == 3 else tpl

        # 创建检测器
        if method == "sift":
            detector = cv2.SIFT_create()
        else:
            detector = cv2.ORB_create(nfeatures=1000)

        kp1, des1 = detector.detectAndCompute(tpl_gray, None)
        kp2, des2 = detector.detectAndCompute(img_gray, None)

        if des1 is None or des2 is None:
            return None

        # 匹配
        if method == "sift":
            matcher = cv2.BFMatcher()
            raw_matches = matcher.knnMatch(des1, des2, k=2)
            # Lowe's ratio test
            good = [m for m, n in raw_matches if m.distance < 0.75 * n.distance]
        else:
            matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
            good = matcher.match(des1, des2)
            good = sorted(good, key=lambda x: x.distance)[:50]

        if len(good) < min_matches:
            logger.debug(f"特征匹配不足: {len(good)} < {min_matches}")
            return None

        # 计算匹配中心点
        src_pts = np.float32([kp1[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
        dst_pts = np.float32([kp2[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)

        try:
            M, mask = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 5.0)
            if M is None:
                return None

            h, w = tpl_gray.shape
            pts = np.float32([[0, 0], [w, 0], [w, h], [0, h]]).reshape(-1, 1, 2)
            dst = cv2.perspectiveTransform(pts, M)

            # 中心点
            cx = int(np.mean(dst[:, 0, 0]))
            cy = int(np.mean(dst[:, 0, 1]))

            # 边界框
            x1, y1 = int(dst[:, 0, 0].min()), int(dst[:, 0, 1].min())
            x2, y2 = int(dst[:, 0, 0].max()), int(dst[:, 0, 1].max())

            inliers = mask.ravel().sum() if mask is not None else len(good)
            conf = inliers / len(good)

            return CVMatch(
                x=cx, y=cy,
                confidence=round(conf, 3),
                bbox=(x1, y1, x2, y2),
                method=f"feature_{method}",
            )
        except Exception as e:
            logger.debug(f"特征匹配homography失败: {e}")
            return None

    # ─── 颜色定位 ─────────────────────────────────────────────────

    def find_by_color(
        self,
        screenshot,
        target_color: tuple,
        tolerance: int = 30,
        min_area: int = 500,
        color_space: str = "bgr",
    ) -> list[CVRegion]:
        """
        按颜色查找区域

        Args:
            screenshot: 截图
            target_color: 目标颜色 (BGR格式)
            tolerance: 颜色容差
            min_area: 最小面积
            color_space: bgr / hsv
        """
        img = self._to_cv(screenshot)

        if color_space == "hsv":
            img = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
            target = np.array(target_color)
        else:
            target = np.array(target_color)

        lower = np.clip(target - tolerance, 0, 255).astype(np.uint8)
        upper = np.clip(target + tolerance, 0, 255).astype(np.uint8)

        mask = cv2.inRange(img, lower, upper)

        # 形态学处理: 去噪 + 填充
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        regions = []
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < min_area:
                continue
            x, y, w, h = cv2.boundingRect(cnt)
            regions.append(CVRegion(
                x=x, y=y, w=w, h=h,
                area=int(area),
                region_type="color_match",
                color=tuple(int(c) for c in target_color),
            ))

        return sorted(regions, key=lambda r: r.area, reverse=True)

    def find_button_by_color(
        self,
        screenshot,
        target_color: tuple,
        tolerance: int = 30,
    ) -> Optional[CVRegion]:
        """查找按钮 (颜色 + 矩形度判断)"""
        regions = self.find_by_color(screenshot, target_color, tolerance, min_area=1000)
        for r in regions:
            # 矩形度: 面积 / 外接矩形面积
            rect_area = r.w * r.h
            if rect_area > 0:
                rectness = r.area / rect_area
                if 0.5 < rectness < 1.2 and 30 < r.w < 800 and 20 < r.h < 200:
                    r.region_type = "button"
                    return r
        return None

    # ─── 轮廓/形状检测 ────────────────────────────────────────────

    def detect_ui_elements(
        self,
        screenshot,
        min_area: int = 500,
        max_area: int = 500000,
    ) -> list[CVRegion]:
        """
        检测UI元素 (按钮、输入框等矩形区域)

        通过边缘检测 + 轮廓发现
        """
        img = self._to_cv(screenshot)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if len(img.shape) == 3 else img

        # 边缘检测
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)
        edges = cv2.Canny(blurred, 50, 150)

        # 膨胀连接边缘
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        edges = cv2.dilate(edges, kernel, iterations=2)
        edges = cv2.erode(edges, kernel, iterations=1)

        contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        regions = []
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < min_area or area > max_area:
                continue

            x, y, w, h = cv2.boundingRect(cnt)

            # 过滤全屏区域
            img_area = img.shape[0] * img.shape[1]
            if w * h > img_area * 0.85:
                continue

            # 分类
            aspect_ratio = w / h if h > 0 else 0
            rectness = area / (w * h) if w * h > 0 else 0

            if 0.3 < aspect_ratio < 10 and rectness > 0.4:
                if aspect_ratio > 3 and h < 100:
                    region_type = "input"       # 宽扁 = 输入框
                elif 0.8 < aspect_ratio < 3 and h < 120:
                    region_type = "button"      # 方正 = 按钮
                else:
                    region_type = "container"   # 其他容器

                regions.append(CVRegion(
                    x=x, y=y, w=w, h=h,
                    area=int(area),
                    region_type=region_type,
                ))

        return sorted(regions, key=lambda r: r.area, reverse=True)

    # ─── 图像对比 ──────────────────────────────────────────────────

    def compare_images(
        self,
        img1,
        img2,
        threshold: float = 0.95,
    ) -> dict:
        """
        对比两张截图差异

        Returns:
            {"similarity": 0.98, "diff_regions": [...], "changed": False}
        """
        a = self._to_cv(img1)
        b = self._to_cv(img2)

        # 统一尺寸
        if a.shape != b.shape:
            b = cv2.resize(b, (a.shape[1], a.shape[0]))

        # 结构相似度
        gray_a = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY) if len(a.shape) == 3 else a
        gray_b = cv2.cvtColor(b, cv2.COLOR_BGR2GRAY) if len(b.shape) == 3 else b

        # 差异图
        diff = cv2.absdiff(gray_a, gray_b)
        _, thresh_img = cv2.threshold(diff, 30, 255, cv2.THRESH_BINARY)

        # 形态学去噪
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
        thresh_img = cv2.morphologyEx(thresh_img, cv2.MORPH_CLOSE, kernel, iterations=2)

        # 找差异区域
        contours, _ = cv2.findContours(thresh_img, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        diff_regions = []
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area > 200:
                x, y, w, h = cv2.boundingRect(cnt)
                diff_regions.append({"x": x, "y": y, "w": w, "h": h, "area": int(area)})

        # 计算相似度
        non_zero = cv2.countNonZero(thresh_img)
        total = thresh_img.shape[0] * thresh_img.shape[1]
        similarity = 1.0 - (non_zero / total) if total > 0 else 1.0

        return {
            "similarity": round(similarity, 4),
            "changed": similarity < threshold,
            "diff_count": len(diff_regions),
            "diff_regions": diff_regions[:20],
        }

    def wait_for_change(
        self,
        screenshot_func,
        baseline=None,
        timeout: int = 10,
        threshold: float = 0.95,
    ) -> bool:
        """等待页面变化 (动画/加载完成检测)"""
        if baseline is None:
            baseline = screenshot_func()

        deadline = time.time() + timeout
        while time.time() < deadline:
            current = screenshot_func()
            result = self.compare_images(baseline, current, threshold)
            if result["changed"]:
                return True
            time.sleep(0.5)
        return False

    # ─── 文字区域检测 (不依赖OCR) ──────────────────────────────────

    def detect_text_regions(self, screenshot) -> list[CVRegion]:
        """
        检测文字区域 (MSER + 形态学)

        用途: 判断某个区域是否包含文字，决定是否需要调用OCR
        """
        img = self._to_cv(screenshot)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if len(img.shape) == 3 else img

        # MSER检测
        mser = cv2.MSER_create()
        mser.setMinArea(50)
        mser.setMaxArea(5000)

        regions_raw, _ = mser.detectRegions(gray)

        # 合并重叠区域
        bboxes = []
        for r in regions_raw:
            x, y, w, h = cv2.boundingRect(r)
            bboxes.append((x, y, w, h))

        # 简单NMS合并
        merged = self._nms(bboxes, overlap_thresh=0.3)

        return [CVRegion(x=x, y=y, w=w, h=h, area=w*h, region_type="text") for x, y, w, h in merged]

    # ─── 图像预处理 ────────────────────────────────────────────────

    def preprocess_for_matching(self, img: np.ndarray) -> np.ndarray:
        """预处理: 增强对比度、降噪"""
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if len(img.shape) == 3 else img
        # CLAHE自适应直方图均衡
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(gray)
        # 降噪
        denoised = cv2.GaussianBlur(enhanced, (3, 3), 0)
        return denoised

    def draw_matches(self, screenshot, matches: list, save_path: str = None) -> np.ndarray:
        """在截图上画出匹配结果 (调试用)"""
        img = self._to_cv(screenshot).copy()

        for m in matches:
            if m.bbox:
                x1, y1, x2, y2 = m.bbox
                cv2.rectangle(img, (x1, y1), (x2, y2), (0, 0, 255), 2)
                cv2.putText(img, f"{m.confidence:.2f}", (x1, y1 - 5),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1)
            cv2.circle(img, (m.x, m.y), 5, (0, 255, 0), -1)

        if save_path:
            cv2.imwrite(save_path, img)
        return img

    # ─── 工具方法 ──────────────────────────────────────────────────

    @staticmethod
    def _to_cv(image) -> np.ndarray:
        """统一转为OpenCV格式 (BGR numpy)"""
        if isinstance(image, np.ndarray):
            if len(image.shape) == 2:
                return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
            return image
        elif isinstance(image, Image.Image):
            return cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
        elif isinstance(image, (str, Path)):
            img = cv2.imread(str(image))
            if img is None:
                raise FileNotFoundError(f"图片不存在: {image}")
            return img
        elif isinstance(image, bytes):
            nparr = np.frombuffer(image, np.uint8)
            return cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        raise TypeError(f"不支持的图片类型: {type(image)}")

    @staticmethod
    def _nms(bboxes: list, overlap_thresh: float = 0.3) -> list:
        """简单非极大值抑制"""
        if not bboxes:
            return []

        bboxes = sorted(bboxes, key=lambda b: b[2] * b[3], reverse=True)
        keep = []

        for bbox in bboxes:
            x1, y1, w1, h1 = bbox
            is_overlap = False
            for kept in keep:
                x2, y2, w2, h2 = kept
                # 计算IoU
                ix = max(0, min(x1 + w1, x2 + w2) - max(x1, x2))
                iy = max(0, min(y1 + h1, y2 + h2) - max(y1, y2))
                intersection = ix * iy
                union = w1 * h1 + w2 * h2 - intersection
                if union > 0 and intersection / union > overlap_thresh:
                    is_overlap = True
                    break
            if not is_overlap:
                keep.append(bbox)

        return keep


# 全局单例
cv_engine = CVEngine()
