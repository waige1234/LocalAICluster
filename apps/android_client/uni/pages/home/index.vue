<template>
  <view class="panel">
    <text class="kicker">ARM64    /    CPU</text>
    <text class="headline">手机算力节点</text>
    <view class="card">
      <text class="title">USB 连接</text>
      <text class="detail">使用数据线接入可信电脑，确认 USB 调试授权。打开节点控制页后，可设置 CPU 线程和内存上限。</text>
      <button @click="open">打开节点控制页</button>
    </view>
    <text class="detail">支持持续运行和 90 秒测试。请保持供电，可通过系统通知停止。Wi-Fi 与公网接入尚未启用。</text>
  </view>
</template>
<script setup>
import { openWorker } from "@/uni_modules/lac-worker"

function open() {
  try {
    if (openWorker()) return
  } catch (error) {
    // Report only a sanitized installation hint.
  }
  uni.showToast({ title: "请使用已集成节点组件的 Android 自定义基座", icon: "none" })
}
</script>
<style scoped>
.panel { padding: 64rpx 48rpx; }
.kicker, .headline, .title, .detail { display: block; }
.kicker { color: #0c6a5b; font-weight: 600; font-size: 26rpx; letter-spacing: 3rpx; }
.headline { margin: 18rpx 0 52rpx; font-size: 56rpx; font-weight: 700; }
.card { padding: 40rpx; background: white; border-radius: 32rpx; margin-bottom: 36rpx; }
.title { font-size: 38rpx; font-weight: 600; }
.detail { color: #506668; margin-top: 24rpx; font-size: 30rpx; line-height: 1.65; }
button { background: #0c6a5b; color: white; margin-top: 44rpx; border-radius: 24rpx; }
</style>
