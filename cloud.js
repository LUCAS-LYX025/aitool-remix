/* #243: WorkBuddy 云服务接入层（静态站，无构建步骤 → SDK 走 CDN 全局形式）。
 *
 * 只做三件事：
 *   1. 按需加载 SDK 并初始化唯一客户端（endpoint / publishableKey / oauthRelayBaseUrl 全部来自
 *      workbuddy_cloud_service 返回的 publicConfig，绝不硬编码来源）。
 *   2. 包住 WorkBuddy 账号登录的「发起 / 回调」两段流程（PKCE 存在当前标签页，必须同标签跳转）。
 *   3. 收藏表 favorites 的拉取 / 覆盖写 / 删除。
 *
 * index.html 用 defer 引入本文件；SDK 与网络调用都推迟到真正需要时才发生，
 * 不影响首页与快报的首屏速度。
 */
(function () {
  'use strict';

  // 来自 workbuddy_cloud_service activate 的 publicConfig（可安全下发到前端）。
  // 注意：endpoint 是该应用当前的发布域名；应用重新发布若换了域名，必须重新 activate
  // 取一次 publicConfig 并同步这里的 endpoint，否则服务端按 Origin 精确匹配会拒绝请求。
  var PUBLIC_CONFIG = {
    endpoint: 'https://aitool-remix-lucas8.app.workbuddy.host',
    oauthRelayBaseUrl: 'https://www.workbuddy.cn/v2/as/genie-baas/oauth',
    publishableKey: 'wbpk_zwJorNFbIyMQ4u1J0A0dxG_6VVfYooZcnhsdEy3VRzng6O7cSxhh126'
  };

  var SDK_URL = 'https://cdn.jsdelivr.net/npm/@tencent-ai/workbuddy-cloud-sdk@dev/lib/index.global.js';
  var TABLE = 'favorites';

  var sdkPromise = null;
  var client = null;

  function loadSdk() {
    if (sdkPromise) return sdkPromise;
    sdkPromise = new Promise(function (resolve, reject) {
      if (window.WorkBuddyCloud && window.WorkBuddyCloud.createWorkBuddyCloud) {
        resolve(window.WorkBuddyCloud);
        return;
      }
      var tag = document.createElement('script');
      tag.src = SDK_URL;
      tag.async = true;
      tag.onload = function () {
        if (window.WorkBuddyCloud && window.WorkBuddyCloud.createWorkBuddyCloud) {
          resolve(window.WorkBuddyCloud);
        } else {
          reject(new Error('云服务 SDK 加载异常'));
        }
      };
      tag.onerror = function () {
        sdkPromise = null;
        reject(new Error('云服务 SDK 加载失败，请检查网络后重试'));
      };
      document.head.appendChild(tag);
    });
    return sdkPromise;
  }

  function ready() {
    if (client) return Promise.resolve(client);
    return loadSdk().then(function (sdk) {
      client = sdk.createWorkBuddyCloud({
        endpoint: PUBLIC_CONFIG.endpoint,
        oauthRelayBaseUrl: PUBLIC_CONFIG.oauthRelayBaseUrl,
        publishableKey: PUBLIC_CONFIG.publishableKey
      });
      return client;
    });
  }

  function unwrap(result) {
    if (result && result.error) throw result.error;
    return result ? result.data : null;
  }

  function getSession() {
    return ready().then(function (cloud) {
      return cloud.auth.getSession().then(unwrap);
    });
  }

  function signIn() {
    return ready().then(function (cloud) {
      var back = new URL(window.location.href);
      // 回调必须落在站点根路径（静态站没有 history fallback），业务参数放在 query 里保留。
      back.pathname = '/';
      ['code', 'state', 'provider'].forEach(function (k) {
        back.searchParams.delete(k);
      });
      return cloud.auth
        .signInWithOAuth({ provider: 'workbuddy', redirectTo: back.toString() })
        .then(function (res) {
          var data = unwrap(res);
          if (!data || !data.url) throw new Error('登录地址获取失败');
          // 必须同标签跳转：PKCE 校验值存在当前标签页的 sessionStorage 里。
          window.location.assign(data.url);
        });
    });
  }

  // 启动时调用一次：处理 ?code= 回调，否则返回 { handled:false }。
  function handleCallback() {
    var url = new URL(window.location.href);
    if (!url.searchParams.has('code') && !url.searchParams.has('error')) {
      return Promise.resolve({ handled: false, session: null });
    }
    var provider = url.searchParams.get('provider');
    if (provider !== 'workbuddy') {
      return Promise.resolve({ handled: false, session: null });
    }
    return ready().then(function (cloud) {
      if (typeof cloud.auth.handleWorkBuddyCallback !== 'function') {
        throw new Error('当前云服务 SDK 不支持该登录方式');
      }
      return cloud.auth.handleWorkBuddyCallback().then(function (res) {
        var session = unwrap(res);
        ['code', 'state', 'provider'].forEach(function (k) {
          url.searchParams.delete(k);
        });
        window.history.replaceState(null, '', url.pathname + url.search + url.hash);
        return { handled: true, session: session || null };
      });
    });
  }

  function signOut() {
    return ready().then(function (cloud) {
      return cloud.auth.signOut().then(unwrap);
    });
  }

  function rowOf(ref, session) {
    var name = session && session.user && session.user.name ? session.user.name : null;
    return {
      item_key: ref.key,
      kind: ref.kind || null,
      section: ref.section || null,
      name: ref.name || ref.key,
      url: ref.url || null,
      tags: Array.isArray(ref.tags) && ref.tags.length ? ref.tags : null,
      owner_name: name
    };
  }

  function pull() {
    return ready().then(function (cloud) {
      return cloud.database
        .from(TABLE)
        .select('item_key, kind, section, name, url, tags')
        .order('created_at', { ascending: true })
        .then(function (res) {
          var rows = unwrap(res) || [];
          return rows.map(function (r) {
            return {
              key: r.item_key,
              kind: r.kind || '其他',
              section: r.section || '',
              name: r.name || r.item_key,
              url: r.url || '',
              tags: r.tags || []
            };
          });
        });
    });
  }

  // upsert 用 (owner_id, item_key) 唯一约束去重；owner_id 由 DEFAULT auth.uid() 填，前端不传。
  function push(refs, session) {
    if (!refs || !refs.length) return Promise.resolve(0);
    return ready().then(function (cloud) {
      var rows = refs.map(function (ref) {
        return rowOf(ref, session);
      });
      return cloud.database
        .from(TABLE)
        .upsert(rows, { onConflict: 'owner_id,item_key' })
        .then(function (res) {
          unwrap(res);
          return rows.length;
        });
    });
  }

  function remove(key) {
    if (!key) return Promise.resolve(0);
    return ready().then(function (cloud) {
      return cloud.database.from(TABLE).delete().eq('item_key', key).then(function (res) {
        unwrap(res);
        return 1;
      });
    });
  }

  // 云服务按 Origin 精确匹配发布域名：换域名（如 GitHub Pages 备份站）访问时云调用必被拒，
  // 这里先自检，让 UI 直接说明原因，而不是让用户点出一个报错。
  var originOk = (function () {
    try {
      return window.location.host === new URL(PUBLIC_CONFIG.endpoint).host;
    } catch (e) {
      return false;
    }
  })();

  window.WBCloud = {
    available: originOk,
    origin: window.location.host,
    expectedOrigin: new URL(PUBLIC_CONFIG.endpoint).host,
    publicConfig: PUBLIC_CONFIG,
    ready: ready,
    getSession: getSession,
    signIn: signIn,
    signOut: signOut,
    handleCallback: handleCallback,
    pull: pull,
    push: push,
    remove: remove
  };
})();
