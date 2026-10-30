#include <stdio.h>
#include <string.h>
#include "sdkconfig.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/semphr.h"
#include "nvs_flash.h"
#include "esp_mac.h"
#include "esp_wifi.h"
#include "esp_eap_client.h"
#include "esp_netif.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "rom/ets_sys.h"
#include "ping/ping_sock.h"
#include "driver/uart.h"

#if defined(CONFIG_ENT_WIFI_SSID)
    #define WIFI_SSID_STR  CONFIG_ENT_WIFI_SSID
    #define WIFI_USER_STR  CONFIG_ENT_WIFI_USERNAME
    #define WIFI_PASS_STR  CONFIG_ENT_WIFI_PASSWORD
#elif defined(CONFIG_EXAMPLE_WIFI_EAP_USERNAME)
    #define WIFI_SSID_STR  CONFIG_EXAMPLE_WIFI_SSID
    #define WIFI_USER_STR  CONFIG_EXAMPLE_WIFI_EAP_USERNAME
    #define WIFI_PASS_STR  CONFIG_EXAMPLE_WIFI_EAP_PASSWORD
#else
    #define WIFI_SSID_STR  "CometNet"
    #define WIFI_USER_STR  "your_username"
    #define WIFI_PASS_STR  "your_password"
#endif

#define HIGH_SPEED_BAUD_RATE  921600
#define PING_INTERVAL_MS      5                           // 5 ms = 200 Hz ping target
#define CSI_GATE_US           3000                        // 3.0 ms gate (allows up to ~330 Hz bursts)
#define CSI_LEN               128

static const char *TAG = "csi_collector";
static SemaphoreHandle_t s_ip_acquired_sem = NULL;
static esp_ip4_addr_t s_gateway_ip;
static uint8_t s_target_bssid[6] = {0};
static int64_t s_last_csi_us = 0;

/* Fast pre-allocated buffer for single-call UART write */
static char s_out_buf[640];

static inline int fast_itoa(char *dst, int8_t val)
{
    char *p = dst;
    if (val < 0) {
        *p++ = '-';
        val = -val;
    }
    if (val >= 100) {
        *p++ = '0' + (val / 100);
        val %= 100;
        *p++ = '0' + (val / 10);
        *p++ = '0' + (val % 10);
    } else if (val >= 10) {
        *p++ = '0' + (val / 10);
        *p++ = '0' + (val % 10);
    } else {
        *p++ = '0' + val;
    }
    return p - dst;
}

static void wifi_csi_rx_cb(void *ctx, wifi_csi_info_t *info)
{
    if (!info || !info->buf || info->len < CSI_LEN) {
        return;
    }

    const wifi_pkt_rx_ctrl_t *rx_ctrl = &info->rx_ctrl;

    /* Drop corrupted PHY frames */
    if (rx_ctrl->rx_state != 0) {
        return;
    }

    /* Filter strictly by connected AP BSSID */
    if (memcmp(info->mac, s_target_bssid, 6) != 0) {
        return;
    }

    /* Anti-burst rate limiter (~330 Hz threshold) */
    int64_t now_us = esp_timer_get_time();
    if ((now_us - s_last_csi_us) < CSI_GATE_US) {
        return;
    }
    s_last_csi_us = now_us;

    /* Mask invalid initial RF word if flagged */
    if (info->first_word_invalid) {
        info->buf[0] = 0;
        info->buf[1] = 0;
        info->buf[2] = 0;
        info->buf[3] = 0;
    }

    /* Serialize to local buffer before emitting over UART */
    int offset = snprintf(s_out_buf, sizeof(s_out_buf), "CSI_DATA,%u,%d,%d,[",
                          (unsigned int)rx_ctrl->timestamp, rx_ctrl->rssi, CSI_LEN);

    for (int i = 0; i < CSI_LEN; i++) {
        offset += fast_itoa(&s_out_buf[offset], (int8_t)info->buf[i]);
        s_out_buf[offset++] = (i == CSI_LEN - 1) ? ']' : ',';
    }
    s_out_buf[offset++] = '\n';
    s_out_buf[offset] = '\0';

    ets_printf("%s", s_out_buf);
}

static void on_wifi_or_ip_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        wifi_event_sta_disconnected_t *disconn = (wifi_event_sta_disconnected_t *)data;
        ESP_LOGW(TAG, "Wi-Fi disconnected (reason: %d), retrying...", disconn->reason);
        esp_wifi_connect();
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t *ev = (ip_event_got_ip_t *)data;
        s_gateway_ip = ev->ip_info.gw;
        ESP_LOGI(TAG, "Connected! Assigned IP: " IPSTR ", Gateway: " IPSTR,
                 IP2STR(&ev->ip_info.ip), IP2STR(&s_gateway_ip));
        xSemaphoreGive(s_ip_acquired_sem);
    }
}

static void connect_enterprise_wifi(void)
{
    s_ip_acquired_sem = xSemaphoreCreateBinary();

    esp_netif_create_default_wifi_sta();

    wifi_init_config_t init_cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init_cfg));

    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, &on_wifi_or_ip_event, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, &on_wifi_or_ip_event, NULL));

    wifi_config_t sta_cfg = { 0 };
    strncpy((char *)sta_cfg.sta.ssid, WIFI_SSID_STR, sizeof(sta_cfg.sta.ssid) - 1);

    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &sta_cfg));

    const char *user = WIFI_USER_STR;
    const char *pass = WIFI_PASS_STR;

    ESP_ERROR_CHECK(esp_eap_client_set_identity((const unsigned char *)user, strlen(user)));
    ESP_ERROR_CHECK(esp_eap_client_set_username((const unsigned char *)user, strlen(user)));
    ESP_ERROR_CHECK(esp_eap_client_set_password((const unsigned char *)pass, strlen(pass)));
    ESP_ERROR_CHECK(esp_wifi_sta_enterprise_enable());

    ESP_ERROR_CHECK(esp_wifi_start());

    ESP_LOGI(TAG, "Connecting to Enterprise SSID '%s' as '%s'...", WIFI_SSID_STR, user);
    xSemaphoreTake(s_ip_acquired_sem, portMAX_DELAY);
}

static void csi_init(void)
{
    ESP_LOGI(TAG, "Initializing CSI configuration...");

    wifi_ap_record_t ap_info = {0};
    ESP_ERROR_CHECK(esp_wifi_sta_get_ap_info(&ap_info));
    memcpy(s_target_bssid, ap_info.bssid, 6);
    ESP_LOGI(TAG, "Locked onto AP BSSID: " MACSTR " (Channel %d)",
             MAC2STR(s_target_bssid), ap_info.primary);

    wifi_csi_config_t csi_config = {
        .lltf_en           = true,
        .htltf_en          = false,
        .stbc_htltf2_en    = false,
        .ltf_merge_en      = false,
        .channel_filter_en = true,
        .manu_scale        = false,
        .shift             = false,
    };

    ESP_ERROR_CHECK(esp_wifi_set_promiscuous(false));
    ESP_ERROR_CHECK(esp_wifi_set_csi_config(&csi_config));
    ESP_ERROR_CHECK(esp_wifi_set_csi_rx_cb(wifi_csi_rx_cb, s_target_bssid));
    ESP_ERROR_CHECK(esp_wifi_set_csi(true));
}

static void start_single_gateway_ping(void)
{
    esp_ping_config_t ping_config = ESP_PING_DEFAULT_CONFIG();
    ping_config.target_addr.u_addr.ip4.addr = s_gateway_ip.addr;
    ping_config.target_addr.type = ESP_IPADDR_TYPE_V4;

    /* Aggressive speed tuning */
    ping_config.interval_ms = 1;   /* 1 ms interval = 1000 Hz (1,000 pings/sec) */
    ping_config.timeout_ms = 200;  /* Short timeout to prevent stale packet buildup */
    ping_config.task_stack_size = 4096;
    ping_config.count = 0;         /* Infinite pinging */

    esp_ping_callbacks_t cbs = {0};
    esp_ping_handle_t ping_handle;

    ESP_ERROR_CHECK(esp_ping_new_session(&ping_config, &cbs, &ping_handle));
    ESP_ERROR_CHECK(esp_ping_start(ping_handle));

    ESP_LOGI(TAG, "Started ultra-high-speed ICMP ping (1 ms interval = 1000 Hz) to Gateway: " IPSTR,
             IP2STR(&s_gateway_ip));
}

void app_main(void)
{
    uart_set_baudrate(UART_NUM_0, HIGH_SPEED_BAUD_RATE);

    esp_err_t ret = nvs_flash_init();
    if (ret == ESP_ERR_NVS_NO_FREE_PAGES || ret == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        ret = nvs_flash_init();
    }
    ESP_ERROR_CHECK(ret);

    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());

    connect_enterprise_wifi();

    /* Disable radio power save to keep RF path open */
    ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));

    csi_init();
    start_single_gateway_ping();

    while (1) {
        vTaskDelay(pdMS_TO_TICKS(10000));
    }
}