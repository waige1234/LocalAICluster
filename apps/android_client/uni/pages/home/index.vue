<template>
  <view class="panel">
    <text class="kicker">ARM64    /    CPU</text>
    <text class="headline">手机算力节点</text>
    <view class="card">
      <text class="title">自动连接</text>
      <text class="detail">首次通过 USB 配对。启动后自动分配资源，优先使用本地链路，断线时可使用 Tailscale。</text>
      <button @click="open">打开节点控制页</button>
    </view>
    <text class="detail">保持供电即可持续待命，支持独立任务与联合推理。可通过系统通知停止。</text>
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
