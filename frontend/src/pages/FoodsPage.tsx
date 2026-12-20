import { useEffect, useState } from "react";
import {
  DeleteOutlined,
  EditOutlined,
  PlusOutlined,
  ReloadOutlined,
  SearchOutlined,
  UploadOutlined,
} from "@ant-design/icons";
import {
  Alert,
  App,
  Button,
  Card,
  Col,
  Empty,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Row,
  Select,
  Space,
  Table,
  Tabs,
  Tag,
  Tooltip,
  Typography,
  Upload,
} from "antd";
import { PageHeader } from "@/layouts/MainLayout";
import { foodApi, recipeApi } from "@/services/api";
import { errorMessage } from "@/services/http";
import { formatVND, MEAL_LABELS } from "@/utils/format";
import type { FoodProduct, Recipe } from "@/types";

const mealTagColor: Record<string, string> = { breakfast: "gold", lunch: "blue", dinner: "purple", snack: "green" };

export default function FoodsPage() {
  const { message } = App.useApp();
  const [tab, setTab] = useState("products");

  // ---------------- Thực phẩm ----------------
  const [products, setProducts] = useState<FoodProduct[]>([]);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState<string | undefined>();
  const [categories, setCategories] = useState<string[]>([]);
  const [loadingProducts, setLoadingProducts] = useState(false);
  const [productModal, setProductModal] = useState(false);
  const [editingProduct, setEditingProduct] = useState<FoodProduct | null>(null);
  const [priceModal, setPriceModal] = useState<FoodProduct | null>(null);
  const [saving, setSaving] = useState(false);
  const [productForm] = Form.useForm();
  const [priceForm] = Form.useForm();
  const [csvResult, setCsvResult] = useState<string | null>(null);
  const [importing, setImporting] = useState(false);

  const loadProducts = async () => {
    setLoadingProducts(true);
    try {
      const { data } = await foodApi.list({ search: search || undefined, category });
      setProducts(data);
    } catch {
      // đã hiển thị lỗi
    } finally {
      setLoadingProducts(false);
    }
  };

  const loadCategories = async () => {
    try {
      const { data } = await foodApi.categories();
      setCategories(data.categories);
    } catch {
      // bỏ qua
    }
  };

  useEffect(() => {
    void loadCategories();
  }, []);

  useEffect(() => {
    void loadProducts();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [category]);

  const openProductModal = (p?: FoodProduct) => {
    setEditingProduct(p || null);
    productForm.resetFields();
    if (p) {
      productForm.setFieldsValue({
        name: p.name,
        unit: p.unit,
        category: p.category,
        calories: p.calories,
        protein: p.protein,
        fat: p.fat,
        carbs: p.carbs,
        description: p.description,
      });
    } else {
      productForm.setFieldsValue({ unit: "kg", category: "Khác" });
    }
    setProductModal(true);
  };

  const submitProduct = async () => {
    try {
      const values = await productForm.validateFields();
      setSaving(true);
      if (editingProduct) {
        await foodApi.update(editingProduct.id, values);
        message.success("Đã cập nhật thực phẩm");
      } else {
        await foodApi.create(values);
        message.success("Đã thêm thực phẩm");
      }
      setProductModal(false);
      await loadProducts();
      await loadCategories();
    } catch (e) {
      if ((e as { errorFields?: unknown }).errorFields) return;
      message.error(errorMessage(e, "Không lưu được thực phẩm"));
    } finally {
      setSaving(false);
    }
  };

  const removeProduct = async (p: FoodProduct) => {
    try {
      await foodApi.remove(p.id);
      message.success("Đã xóa thực phẩm");
      await loadProducts();
    } catch (e) {
      message.error(errorMessage(e, "Không xóa được thực phẩm"));
    }
  };

  const openPriceModal = (p: FoodProduct) => {
    priceForm.resetFields();
    priceForm.setFieldsValue({ source: "Người dùng nhập", is_estimated: false });
    setPriceModal(p);
  };

  const submitPrice = async () => {
    if (!priceModal) return;
    try {
      const values = await priceForm.validateFields();
      setSaving(true);
      await foodApi.addPrice(priceModal.id, {
        price: values.price,
        source: values.source || "Người dùng nhập",
        is_estimated: !!values.is_estimated,
      });
      message.success("Đã cập nhật giá");
      setPriceModal(null);
      await loadProducts();
    } catch (e) {
      if ((e as { errorFields?: unknown }).errorFields) return;
      message.error(errorMessage(e, "Không lưu được giá"));
    } finally {
      setSaving(false);
    }
  };

  const uploadCsv = async (file: File) => {
    setImporting(true);
    try {
      const { data } = await foodApi.importCsv(file);
      setCsvResult(`Đã nhập CSV: tạo mới ${data.created}, cập nhật ${data.updated}, thêm ${data.prices_added} giá${data.error_count ? `, ${data.error_count} dòng lỗi` : ""}.`);
      message.success("Nhập CSV hoàn tất");
      await loadProducts();
      await loadCategories();
    } catch (e) {
      message.error(errorMessage(e, "Nhập CSV thất bại"));
    } finally {
      setImporting(false);
    }
    return false;
  };

  // ---------------- Món ăn ----------------
  const [recipes, setRecipes] = useState<Recipe[]>([]);
  const [recipeSearch, setRecipeSearch] = useState("");
  const [recipeMeal, setRecipeMeal] = useState<string | undefined>();
  const [loadingRecipes, setLoadingRecipes] = useState(false);
  const [recipeModal, setRecipeModal] = useState(false);
  const [editingRecipe, setEditingRecipe] = useState<Recipe | null>(null);
  const [detailRecipe, setDetailRecipe] = useState<Recipe | null>(null);
  const [recipeForm] = Form.useForm();

  const loadRecipes = async () => {
    setLoadingRecipes(true);
    try {
      const { data } = await recipeApi.list({ search: recipeSearch || undefined, meal_type: recipeMeal });
      setRecipes(data);
    } catch {
      // bỏ qua
    } finally {
      setLoadingRecipes(false);
    }
  };

  useEffect(() => {
    void loadRecipes();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [recipeMeal]);

  const openRecipeModal = (r?: Recipe) => {
    setEditingRecipe(r || null);
    recipeForm.resetFields();
    if (r) {
      recipeForm.setFieldsValue({
        name: r.name,
        description: r.description,
        image_url: r.image_url,
        meal_type: r.meal_type,
        cook_minutes: r.cook_minutes,
        servings: r.servings,
        instructions: r.instructions,
        calories: r.calories,
        tags: r.tags,
        ingredients: r.ingredients.map((i) => ({
          product_id: i.product_id || undefined,
          name: i.name,
          quantity: i.quantity,
          unit: i.unit,
        })),
      });
    } else {
      recipeForm.setFieldsValue({
        meal_type: "lunch",
        cook_minutes: 20,
        servings: 1,
        instructions: [""],
        tags: [],
        ingredients: [{ name: "", quantity: 1, unit: "" }],
      });
    }
    setRecipeModal(true);
  };

  const submitRecipe = async () => {
    try {
      const values = await recipeForm.validateFields();
      setSaving(true);
      const payload = {
        name: values.name,
        description: values.description || "",
        image_url: values.image_url || "",
        meal_type: values.meal_type,
        cook_minutes: values.cook_minutes,
        servings: values.servings,
        instructions: (values.instructions || []).filter((s: string) => s && s.trim()),
        calories: values.calories ?? null,
        tags: values.tags || [],
        ingredients: (values.ingredients || []).map((i: { product_id?: string; name: string; quantity: number; unit: string }) => ({
          product_id: i.product_id || null,
          name: i.name,
          quantity: i.quantity,
          unit: i.unit || "",
        })),
      };
      if (editingRecipe) {
        await recipeApi.update(editingRecipe.id, payload as never);
        message.success("Đã cập nhật món ăn");
      } else {
        await recipeApi.create(payload);
        message.success("Đã thêm món ăn");
      }
      setRecipeModal(false);
      await loadRecipes();
    } catch (e) {
      if ((e as { errorFields?: unknown }).errorFields) return;
      message.error(errorMessage(e, "Không lưu được món ăn"));
    } finally {
      setSaving(false);
    }
  };

  const removeRecipe = async (r: Recipe) => {
    try {
      await recipeApi.remove(r.id);
      message.success("Đã xử lý xóa món ăn");
      await loadRecipes();
    } catch (e) {
      message.error(errorMessage(e, "Không xóa được món ăn"));
    }
  };

  return (
    <div>
      <PageHeader
        title="Quản lý thực phẩm & món ăn"
        subtitle="Dữ liệu nền cho gợi ý bữa ăn, giá tham khảo và RAG"
        extra={
          tab === "products" ? (
            <Space wrap>
              <Upload accept=".csv" showUploadList={false} beforeUpload={uploadCsv}>
                <Button icon={<UploadOutlined />} loading={importing}>Nhập CSV</Button>
              </Upload>
              <Button type="primary" icon={<PlusOutlined />} onClick={() => openProductModal()}>
                Thêm thực phẩm
              </Button>
            </Space>
          ) : (
            <Button type="primary" icon={<PlusOutlined />} onClick={() => openRecipeModal()}>
              Thêm món ăn
            </Button>
          )
        }
      />

      <Tabs
        activeKey={tab}
        onChange={setTab}
        items={[
          {
            key: "products",
            label: `Thực phẩm (${products.length})`,
            children: (
              <>
                {csvResult && (
                  <Alert type="success" showIcon message={csvResult} closable onClose={() => setCsvResult(null)} style={{ marginBottom: 12 }} />
                )}
                <Card style={{ marginBottom: 12 }}>
                  <Space wrap>
                    <Input
                      allowClear
                      prefix={<SearchOutlined />}
                      placeholder="Tìm thực phẩm..."
                      value={search}
                      onChange={(e) => setSearch(e.target.value)}
                      onPressEnter={() => void loadProducts()}
                      style={{ width: 240 }}
                    />
                    <Select
                      allowClear
                      placeholder="Nhóm thực phẩm"
                      value={category}
                      onChange={setCategory}
                      style={{ width: 180 }}
                      options={categories.map((c) => ({ value: c, label: c }))}
                    />
                    <Button type="primary" onClick={() => void loadProducts()}>Tìm</Button>
                    <Tooltip title="Tải lại">
                      <Button icon={<ReloadOutlined />} onClick={() => void loadProducts()} />
                    </Tooltip>
                  </Space>
                  <Typography.Paragraph type="secondary" style={{ marginTop: 10, marginBottom: 0, fontSize: 12 }}>
                    CSV cần cột: <code>name, unit, category, calories, protein, fat, carbs, description, price, source, is_estimated</code>.
                    Giá nhập từ CSV là giá tham khảo do bạn xác định nguồn — hệ thống không tự crawl giá.
                  </Typography.Paragraph>
                </Card>
                <Card>
                  <Table
                    rowKey="id"
                    loading={loadingProducts}
                    dataSource={products}
                    scroll={{ x: 980 }}
                    locale={{ emptyText: <Empty description="Chưa có thực phẩm. Hãy nhập CSV hoặc thêm thủ công." /> }}
                    pagination={{ pageSize: 12, showSizeChanger: false }}
                    columns={[
                      { title: "Tên thực phẩm", dataIndex: "name", width: 200 },
                      { title: "Nhóm", dataIndex: "category", width: 130 },
                      { title: "Đơn vị", dataIndex: "unit", width: 80 },
                      {
                        title: "Calo/100g",
                        dataIndex: "calories",
                        width: 100,
                        align: "right",
                        render: (v: number | null) => (v !== null ? `${v}` : "—"),
                      },
                      {
                        title: "Giá tham khảo",
                        dataIndex: "latest_price",
                        width: 200,
                        render: (v: number | null, row) =>
                          v === null ? (
                            <Tag>Chưa có giá</Tag>
                          ) : (
                            <div>
                              <Typography.Text strong>{formatVND(v)}</Typography.Text>
                              <div>
                                <Tag color={row.price_is_estimated ? "gold" : "green"} style={{ fontSize: 11 }}>
                                  {row.price_is_estimated ? "Ước tính" : "Giá nhập"}
                                </Tag>
                                <Typography.Text type="secondary" style={{ fontSize: 11 }}>
                                  {row.price_source}
                                </Typography.Text>
                              </div>
                            </div>
                          ),
                      },
                      {
                        title: "",
                        key: "actions",
                        width: 150,
                        render: (_, row) => (
                          <Space size={2}>
                            <Tooltip title="Cập nhật giá">
                              <Button size="small" type="text" onClick={() => openPriceModal(row)}>
                                Giá
                              </Button>
                            </Tooltip>
                            <Button size="small" type="text" icon={<EditOutlined />} onClick={() => openProductModal(row)} aria-label="Sửa" />
                            <Popconfirm title="Xóa thực phẩm này?" onConfirm={() => removeProduct(row)} okText="Xóa" cancelText="Hủy">
                              <Button size="small" type="text" danger icon={<DeleteOutlined />} aria-label="Xóa" />
                            </Popconfirm>
                          </Space>
                        ),
                      },
                    ]}
                  />
                </Card>
              </>
            ),
          },
          {
            key: "recipes",
            label: `Món ăn (${recipes.length})`,
            children: (
              <>
                <Card style={{ marginBottom: 12 }}>
                  <Space wrap>
                    <Input
                      allowClear
                      prefix={<SearchOutlined />}
                      placeholder="Tìm món ăn..."
                      value={recipeSearch}
                      onChange={(e) => setRecipeSearch(e.target.value)}
                      onPressEnter={() => void loadRecipes()}
                      style={{ width: 240 }}
                    />
                    <Select
                      allowClear
                      placeholder="Loại bữa"
                      value={recipeMeal}
                      onChange={setRecipeMeal}
                      style={{ width: 160 }}
                      options={Object.entries(MEAL_LABELS).map(([value, label]) => ({ value, label }))}
                    />
                    <Button type="primary" onClick={() => void loadRecipes()}>Tìm</Button>
                  </Space>
                </Card>
                {recipes.length === 0 && !loadingRecipes ? (
                  <Card><Empty description="Chưa có món ăn" /></Card>
                ) : (
                  <Row gutter={[16, 16]}>
                    {recipes.map((r) => (
                      <Col xs={24} md={12} xl={8} key={r.id}>
                        <Card
                          size="small"
                          title={<Typography.Text strong>{r.name}</Typography.Text>}
                          extra={<Tag color={mealTagColor[r.meal_type]}>{MEAL_LABELS[r.meal_type]}</Tag>}
                          actions={[
                            <Button key="view" type="link" size="small" onClick={() => setDetailRecipe(r)}>Chi tiết</Button>,
                            <Button key="edit" type="link" size="small" icon={<EditOutlined />} onClick={() => openRecipeModal(r)}>Sửa</Button>,
                            <Popconfirm key="del" title="Xóa món ăn này?" onConfirm={() => removeRecipe(r)} okText="Xóa" cancelText="Hủy">
                              <Button type="link" size="small" danger icon={<DeleteOutlined />}>Xóa</Button>
                            </Popconfirm>,
                          ]}
                        >
                          <Typography.Paragraph type="secondary" ellipsis={{ rows: 2 }} style={{ minHeight: 44 }}>
                            {r.description || "Chưa có mô tả"}
                          </Typography.Paragraph>
                          <Space wrap size={4}>
                            <Tag>⏱ {r.cook_minutes} phút</Tag>
                            <Tag>🍽 {r.servings} người</Tag>
                            <Tag color={r.cost_is_estimated ? "gold" : "green"}>
                              {formatVND(r.estimated_cost)} {r.cost_is_estimated ? "(ước tính)" : ""}
                            </Tag>
                            {r.calories && <Tag>🔥 {r.calories} kcal</Tag>}
                          </Space>
                          {r.tags.length > 0 && (
                            <div style={{ marginTop: 6 }}>
                              {r.tags.map((t) => <Tag key={t} style={{ fontSize: 11 }}>{t}</Tag>)}
                            </div>
                          )}
                        </Card>
                      </Col>
                    ))}
                  </Row>
                )}
              </>
            ),
          },
        ]}
      />

      {/* Modal thực phẩm */}
      <Modal
        title={editingProduct ? "Sửa thực phẩm" : "Thêm thực phẩm"}
        open={productModal}
        onCancel={() => setProductModal(false)}
        onOk={submitProduct}
        confirmLoading={saving}
        okText={editingProduct ? "Cập nhật" : "Thêm"}
        cancelText="Hủy"
        destroyOnClose
      >
        <Form form={productForm} layout="vertical" requiredMark={false} preserve={false}>
          <Form.Item name="name" label="Tên thực phẩm" rules={[{ required: true, message: "Nhập tên thực phẩm" }]}>
            <Input placeholder="VD: Ức gà" />
          </Form.Item>
          <Row gutter={12}>
            <Col span={12}>
              <Form.Item name="unit" label="Đơn vị" rules={[{ required: true }]}>
                <Input placeholder="kg, quả, hộp..." />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="category" label="Nhóm thực phẩm" rules={[{ required: true }]}>
                <Input placeholder="Thịt, Rau củ..." />
              </Form.Item>
            </Col>
          </Row>
          {!editingProduct && (
            <Row gutter={12}>
              <Col span={12}>
                <Form.Item name="price" label="Giá tham khảo / đơn vị (VNĐ)">
                  <InputNumber style={{ width: "100%" }} min={0} step={1000} />
                </Form.Item>
              </Col>
              <Col span={12}>
                <Form.Item name="price_source" label="Nguồn giá" initialValue="Người dùng nhập">
                  <Input placeholder="VD: Đi chợ ngày 19/12" />
                </Form.Item>
              </Col>
            </Row>
          )}
          <Row gutter={12}>
            <Col span={6}>
              <Form.Item name="calories" label="Calo/100g"><InputNumber style={{ width: "100%" }} min={0} /></Form.Item>
            </Col>
            <Col span={6}>
              <Form.Item name="protein" label="Đạm (g)"><InputNumber style={{ width: "100%" }} min={0} /></Form.Item>
            </Col>
            <Col span={6}>
              <Form.Item name="fat" label="Béo (g)"><InputNumber style={{ width: "100%" }} min={0} /></Form.Item>
            </Col>
            <Col span={6}>
              <Form.Item name="carbs" label="Carb (g)"><InputNumber style={{ width: "100%" }} min={0} /></Form.Item>
            </Col>
          </Row>
          <Form.Item name="description" label="Mô tả">
            <Input.TextArea rows={2} maxLength={2000} />
          </Form.Item>
        </Form>
      </Modal>

      {/* Modal cập nhật giá */}
      <Modal
        title={`Cập nhật giá: ${priceModal?.name || ""}`}
        open={!!priceModal}
        onCancel={() => setPriceModal(null)}
        onOk={submitPrice}
        confirmLoading={saving}
        okText="Lưu giá"
        cancelText="Hủy"
        destroyOnClose
      >
        <Form form={priceForm} layout="vertical" requiredMark={false} preserve={false}>
          <Form.Item name="price" label={`Giá (VNĐ / ${priceModal?.unit || "đơn vị"})`} rules={[{ required: true, message: "Nhập giá" }]}>
            <InputNumber style={{ width: "100%" }} min={1} step={1000} />
          </Form.Item>
          <Form.Item name="source" label="Nguồn giá" rules={[{ required: true, message: "Ghi rõ nguồn giá" }]}>
            <Input placeholder="VD: Bách Hóa Xanh 19/12, đi chợ..." />
          </Form.Item>
          <Form.Item name="is_estimated" label="Đây là giá ước tính (chưa xác minh)">
            <Select
              options={[
                { value: false, label: "Không — giá đã kiểm chứng từ nguồn" },
                { value: true, label: "Có — chỉ là ước tính" },
              ]}
            />
          </Form.Item>
          <Alert type="info" showIcon message="Mỗi lần cập nhật sẽ lưu thành một bản ghi lịch sử giá mới." />
        </Form>
      </Modal>

      {/* Modal món ăn */}
      <Modal
        title={editingRecipe ? "Sửa món ăn" : "Thêm món ăn"}
        open={recipeModal}
        onCancel={() => setRecipeModal(false)}
        onOk={submitRecipe}
        confirmLoading={saving}
        okText={editingRecipe ? "Cập nhật" : "Thêm"}
        cancelText="Hủy"
        width={720}
        destroyOnClose
      >
        <Form form={recipeForm} layout="vertical" requiredMark={false} preserve={false}>
          <Row gutter={12}>
            <Col xs={24} sm={14}>
              <Form.Item name="name" label="Tên món" rules={[{ required: true, message: "Nhập tên món" }]}>
                <Input placeholder="VD: Trứng chiên cà chua" />
              </Form.Item>
            </Col>
            <Col xs={12} sm={5}>
              <Form.Item name="meal_type" label="Loại bữa" rules={[{ required: true }]}>
                <Select options={Object.entries(MEAL_LABELS).map(([value, label]) => ({ value, label }))} />
              </Form.Item>
            </Col>
            <Col xs={12} sm={5}>
              <Form.Item name="cook_minutes" label="Thời gian (phút)" rules={[{ required: true }]}>
                <InputNumber style={{ width: "100%" }} min={1} max={600} />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={12}>
            <Col xs={12} sm={6}>
              <Form.Item name="servings" label="Khẩu phần (người)" rules={[{ required: true }]}>
                <InputNumber style={{ width: "100%" }} min={1} max={50} />
              </Form.Item>
            </Col>
            <Col xs={12} sm={6}>
              <Form.Item name="calories" label="Calo / khẩu phần">
                <InputNumber style={{ width: "100%" }} min={0} />
              </Form.Item>
            </Col>
            <Col xs={24} sm={12}>
              <Form.Item name="tags" label="Thẻ (tags)">
                <Select mode="tags" placeholder="tiết kiệm, nhanh, giàu đạm" open={false} tokenSeparators={[","]} />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item name="description" label="Mô tả">
            <Input.TextArea rows={2} maxLength={4000} />
          </Form.Item>
          <Form.Item name="image_url" label="URL hình minh họa (không bắt buộc)">
            <Input placeholder="https://..." maxLength={500} />
          </Form.Item>
          <Form.Item label="Nguyên liệu" required>
            <Form.List name="ingredients">
              {(fields, { add, remove }) => (
                <>
                  {fields.map((field) => (
                    <Row gutter={8} key={field.key} style={{ marginBottom: 8 }}>
                      <Col xs={24} sm={8}>
                        <Form.Item name={[field.name, "product_id"]} noStyle>
                          <Select
                            allowClear
                            showSearch
                            optionFilterProp="label"
                            placeholder="Chọn thực phẩm (để tính giá)"
                            options={products.map((p) => ({ value: p.id, label: `${p.name} (${p.unit})` }))}
                            onChange={(v) => {
                              const p = products.find((x) => x.id === v);
                              if (p) {
                                const ing = recipeForm.getFieldValue("ingredients");
                                ing[field.name].name = p.name;
                                ing[field.name].unit = p.unit;
                                recipeForm.setFieldValue("ingredients", ing);
                              }
                            }}
                          />
                        </Form.Item>
                      </Col>
                      <Col xs={10} sm={6}>
                        <Form.Item name={[field.name, "name"]} noStyle rules={[{ required: true, message: "Tên nguyên liệu" }]}>
                          <Input placeholder="Tên nguyên liệu" />
                        </Form.Item>
                      </Col>
                      <Col xs={6} sm={4}>
                        <Form.Item name={[field.name, "quantity"]} noStyle rules={[{ required: true, message: "SL" }]}>
                          <InputNumber min={0.01} style={{ width: "100%" }} placeholder="SL" />
                        </Form.Item>
                      </Col>
                      <Col xs={6} sm={4}>
                        <Form.Item name={[field.name, "unit"]} noStyle>
                          <Input placeholder="Đơn vị" />
                        </Form.Item>
                      </Col>
                      <Col xs={2} sm={2}>
                        <Button danger type="text" icon={<DeleteOutlined />} onClick={() => remove(field.name)} aria-label="Xóa nguyên liệu" />
                      </Col>
                    </Row>
                  ))}
                  <Button type="dashed" block icon={<PlusOutlined />} onClick={() => add({ name: "", quantity: 1, unit: "" })}>
                    Thêm nguyên liệu
                  </Button>
                </>
              )}
            </Form.List>
          </Form.Item>
          <Form.Item label="Các bước chế biến">
            <Form.List name="instructions">
              {(fields, { add, remove }) => (
                <>
                  {fields.map((field, idx) => (
                    <Space key={field.key} style={{ display: "flex", marginBottom: 6 }} align="baseline">
                      <Typography.Text type="secondary">{idx + 1}.</Typography.Text>
                      <Form.Item name={field.name} noStyle>
                        <Input placeholder="Mô tả bước làm" style={{ width: 480, maxWidth: "100%" }} />
                      </Form.Item>
                      <Button type="text" danger icon={<DeleteOutlined />} onClick={() => remove(field.name)} aria-label="Xóa bước" />
                    </Space>
                  ))}
                  <Button type="dashed" size="small" icon={<PlusOutlined />} onClick={() => add("")}>
                    Thêm bước
                  </Button>
                </>
              )}
            </Form.List>
          </Form.Item>
        </Form>
      </Modal>

      {/* Modal chi tiết món */}
      <Modal
        title={detailRecipe?.name}
        open={!!detailRecipe}
        onCancel={() => setDetailRecipe(null)}
        footer={null}
        width={620}
      >
        {detailRecipe && (
          <>
            <Space wrap style={{ marginBottom: 12 }}>
              <Tag color={mealTagColor[detailRecipe.meal_type]}>{MEAL_LABELS[detailRecipe.meal_type]}</Tag>
              <Tag>⏱ {detailRecipe.cook_minutes} phút</Tag>
              <Tag>🍽 {detailRecipe.servings} người</Tag>
              <Tag color={detailRecipe.cost_is_estimated ? "gold" : "green"}>
                {formatVND(detailRecipe.estimated_cost)} {detailRecipe.cost_is_estimated ? "(ước tính)" : ""}
              </Tag>
              {detailRecipe.calories && <Tag>🔥 {detailRecipe.calories} kcal</Tag>}
            </Space>
            {detailRecipe.description && <Typography.Paragraph>{detailRecipe.description}</Typography.Paragraph>}
            <Typography.Title level={5}>Nguyên liệu</Typography.Title>
            <Table
              rowKey="id"
              size="small"
              pagination={false}
              dataSource={detailRecipe.ingredients}
              columns={[
                { title: "Nguyên liệu", dataIndex: "name" },
                { title: "Số lượng", render: (_, r) => `${r.quantity} ${r.unit}` },
                {
                  title: "Chi phí",
                  align: "right",
                  render: (_, r) => (r.line_cost !== null ? formatVND(r.line_cost) : <Tag>Chưa có giá</Tag>),
                },
              ]}
            />
            <Typography.Title level={5} style={{ marginTop: 14 }}>Cách làm</Typography.Title>
            <ol style={{ paddingLeft: 20 }}>
              {detailRecipe.instructions.map((s, i) => <li key={i}>{s}</li>)}
            </ol>
          </>
        )}
      </Modal>
    </div>
  );
}
