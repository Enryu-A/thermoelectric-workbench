# Contributing · 参与贡献

A useful issue contains an expected value, an observed value and the smallest **synthetic** input that shows the difference. Include the Python and browser versions, exact command, units and relevant model assumptions. Chinese and English are both welcome.

1. Keep changes scoped. Separate presentation changes from scientific logic.
2. Add a test for the original failure and at least one boundary condition. For numerical changes use an independent calculation or a published definition. Document the supported formats and conditions.
3. Follow the [test instructions](tests/README.md). Mention optional checks you skipped and why.
4. Review changes for private paths, solver inputs, credentials, unpublished results and generated files. Include only material you have the right to contribute under the project license.

修改在线演示时，在本机用固定的合成构建器生成新 HTML，复查截图和网络请求。不要拿个人工作台快照替换公开演示。详见[测试说明](tests/README.md)。

For sensitive reports, see [SECURITY.md](SECURITY.md).
